# Decisions

Append-only. Each entry: the decision, its reason, and what would reverse it. Entries are
never edited; a change is a later entry naming what it supersedes.

Seeded 2026-09-05 from the scoping session that created this repository.

## D001 — Documentation before code

`docs/PRE-REGISTRATION.md`, `docs/RUBRIC.md` and `CONTRACTS.md` freeze before `src/` exists.
The project's argument is that a measurement was published without a stated protocol.
Improvising this one would be self-refuting, and git history is the only evidence of
ordering that cannot be reconstructed after the fact.

**Reverses if:** nothing.

## D002 — Repository named `cyclegraph`

Frank Gilbreth's c.1913 instrument: a small lamp fixed to a worker's hand, photographed at
long exposure, the developed plate showing the path of one work cycle. This is the same
measurement from the hand's own point of view, a century later and at 10,000 hours.
Consistent with the sibling naming line — `vernier`, `assay`, `plumb`, `titer`, `sonar` —
where the name is the instrument the project is.

**Reverses if:** nothing.

## D003 — HAL is the index; RULA and REBA are not

**Decision.** The Hand Activity Level axis of the ACGIH TLV is the index. RULA and REBA are
not used.

**Rationale.** RULA and REBA score trunk, neck, legs and upper arm. A head-mounted camera
never sees a trunk. Every published video-ergonomics system is third-person for this reason,
and building on RULA/REBA from an egocentric viewpoint would be building on an ill-posed
foundation. HAL, the Strain Index and OCRA are hand-and-wrist instruments designed for
repetitive manufacturing work and score what this viewpoint does see.

**Evidence.** `docs/COVERAGE.md` maps every input of the TLV and of the Strain Index against
what is observable here. `docs/SURVEY.md` records the third-person finding; it is `[S]` and
gates the project until opened.

**Alternatives rejected.** RULA/REBA on the observable distal subset — a partial score
against a whole-body scale is not interpretable. A new video-native index — invites "why
should I believe your index" and forfeits decades of occupational-health validation.

**Reverses if:** egocentric whole-body pose estimation becomes reliable enough on fisheye
imagery that the proximal segments RULA/REBA need are recoverable. The camera motion carries
some trunk information in principle; nothing here depends on that.

## D004 — Unobservable inputs are reported absent, never estimated

Peak force cannot be read from video. It is recorded `null` with a reason string, and the
TLV is never evaluated.

An imputed force would look plausible, propagate into every downstream number, and be wrong
by an offset no internal check could detect — while converting a gap a reader can see into
an error they cannot.

**Reverses if:** nothing. An instrumented subset with measured force would be a different
study, not an amendment to this one.

## D005 — Spectral frequency is primary; transition-counting is the cross-check

**Decision.** Exertion frequency is estimated spectrally from the manipulation series.
Transition-counting runs on the same clips as a cross-check and is the subject of H2.

**Rationale.** Counting exertions requires deciding where one ends and the next begins,
which is where label noise concentrates and where an arbitrary debounce threshold silently
sets the answer. Spectral estimation never locates a boundary. Cyclic work has a dominant
frequency; recovering it is a well-posed signal problem rather than an annotation problem.

**Evidence.** `docs/RUBRIC.md` fixes the debounce at 0.5 s and records it on every segment,
precisely because the count is a function of it.

**Alternatives rejected.** A learned temporal segmenter — needs labels this project does not
have. Duty cycle only, no frequency — HAL needs both, and duty cycle alone cannot
distinguish slow heavy work from fast light work.

**Reverses if:** H2 fails and the disagreement traces to the spectral side.

## D006 — Corpus-level reporting only; worker *and* factory are variance units

Both identifiers are load-bearing for interval estimation and appear in no published number.
This goes further than `../vernier/docs/ETHICS.md`, which protects individuals but reports
nothing at site level either way.

Factory-level aggregation would expose sites: a finding about an identifiable workplace
whose operators never participated, where the people carrying the consequences are the
workers there. 85 sites with published client sectors are not meaningfully anonymous.

Enforced in `CONTRACTS.md` — `ExposureAggregate` has no field able to carry an identifier —
rather than by convention, because a rule enforced by intention survives as long as
attention does.

**Reverses if:** nothing, at this consent basis. A study run with the participation of the
sites concerned would be a different study with a different document.

## D007 — A new ethics basis, not an extension of `vernier`'s

`../vernier/docs/ETHICS.md` explicitly disclaims claims about labour practice. cyclegraph
makes one. Widening that document to cover this work would damage the credibility of both;
`docs/ETHICS.md` states its own basis and is narrower in what it permits.

**Reverses if:** nothing.

## D008 — Self-documented ethics, no external review, and that is a disclosed weakness

**Decision.** The ethics basis is self-documented. No IRB or equivalent review is sought
before v1.

**Rationale.** No institutional affiliation is available to route a review through, and the
alternative — proceeding while claiming review is forthcoming — would be worse than
proceeding while saying plainly that there is none.

**Evidence.** The aggregation floor is enforced schema-side rather than by policy, which is
the strongest mitigation available without a reviewer.

**Alternatives rejected.** Seeking review first — weeks, and it needs an affiliation.
Proceeding silently — the failure mode this repository exists to criticise.

**Reverses if:** an affiliation becomes available, or any finding moves toward a
site-identifiable claim. The second is a hard trigger, not a preference.

## D009 — No expert anchor, and the claim is downgraded to match

**Decision.** No certified ergonomist scores a sample. v1 does not claim to measure HAL
accurately.

**Rationale.** None is available. The honest consequence is a downgrade, not a
reinterpretation of what the remaining evidence shows: internal consistency and literature
plausibility are not validation, and the README says so above the fold rather than in a
limitations section.

**Evidence.** H3 is labelled a plausibility check wherever it appears. `docs/COVERAGE.md`
names the missing agreement statistic as the project's largest gap.

**Alternatives rejected.** Treating agreement with the vendor's own labels as validation —
that measures agreement with a judge whose 2-hands figure `vernier` found off by ~6pp.
Self-rating by the author — not an independent context, and not a qualification.

**Reverses if:** an ergonomist becomes available. `docs/RUBRIC.md` fixes the protocol in
advance so the result would be reportable whatever it said.

## D010 — Analysis rate is 4 Hz

Nyquist is then 2 Hz, or 120 exertions per minute, spanning the range the HAL scale is
defined over. A lower rate would alias fast repetitive work into a plausible slow frequency,
and the aliasing would bias exposure *downward* — the direction that flatters the corpus,
which is the direction an unforced error should never run.

**Reverses if:** H1's sampling-rate bound fails between 4 Hz and 8 Hz, which would mean 4 Hz
is already too coarse for duty cycle, not only for frequency.

## D011 — The raw release only; the evaluation release cannot support this

`builddotai/Egocentric-10K-Evaluation`'s `frame_id` is a bare UUID carrying no factory,
worker, clip or timestamp (`../vernier/docs/UPSTREAM-FINDINGS.md`). No clip can be
reconstructed from it and no duty cycle computed. The raw corpus is 19,495 h265 WebDataset
shards, reachable a frame at a time over HTTP range requests via ffmpeg's `subfile`
protocol, established in `../vernier/docs/DECISIONS.md`.

**Reverses if:** a release ships clip-linked frame identifiers.

## D012 — One factory end to end before any stratified draw

The pilot is every clip in a single factory, fixed as the first in the pinned revision's
sorted manifest rather than chosen after inspection. It exercises decode, labelling, duty
cycle, spectral frequency and aggregation at a scale that can be inspected by eye. The
stratified draw follows only if the pilot's gates pass.

**Reverses if:** the pilot factory turns out to be degenerate — a single task, or too few
workers to estimate a design effect. That would be a documented re-draw with the reason, not
a silent one.

## D013 — HAL mapping from the published equations; `scale_rev` names the fit

**Decision.** `HALScore` is computed by one of two peer-reviewed regression fits to the ACGIH
2001 look-up table, and `scale_rev` records which: `radwin-2015-freq-dc` (Radwin et al.
2015, `HAL = 6.56 ln D [F^1.31 / (1 + 3.18 F^1.31)]`, residual SD 1.18) or
`akkas-2015-speed-dc` (Akkas et al. 2015, `HAL = 10 σ(−15.87 + 0.02 D + 2.25 ln S)`, S in
mm/s, validation R² 0.99, MSE 0.16). Supersedes `docs/RUBRIC.md`'s "the ACGIH TLV
documentation must be obtained" and `docs/METHOD.md` E6's "the standard's purchase price".

**Rationale.** `docs/SURVEY.md` S3 opened both papers on 2026-09-05. The prior text asserted
a blocker that did not exist; a project whose argument is that measurements get published
without protocols does not get to keep a false blocker in its own protocol once it is known
to be false. The ACGIH document remains the authority, and every record says the number is a
fit to its table, not the table.

**Evidence.** Golden tests hold each equation to the paper's Table 3 cells within the paper's
residual (`tests/test_hal_mapping.py`, W2).

**Alternatives rejected.** Purchasing the ACGIH document anyway — it adds the table the
papers already reproduce and does not add a validation. Using the 2001 linear model the
committee used — Radwin 2015 shows it under-predicts both tails and is not a continuous
function.

**Reverses if:** ACGIH publishes a revised HAL table whose cells differ from the 2001 table
by more than the fitted residual, in which case a new `scale_rev` is added and the old one is
kept for records already written.

## D014 — Two frequency-axis paths; hand speed is primary, spectral is the cross-check

**Decision.** The manipulation-series spectral peak measures manipulation-*bout* frequency,
which is a lower bound on exertion frequency: a hand stays "manipulating" through ten
consecutive screw turns that the TLV counts as ten exertions. It is retained as the
cross-check and reported as a lower bound. **Primary HAL comes from the speed–duty-cycle
path:** RMS hand speed from optical flow inside detector hand boxes (100DOH, MIT; EgoHOS as
fallback segmenter), with camera ego-motion estimated from the **complement** of the hand
mask and subtracted, sampled at the pre-registered 4 Hz using a frame pair (t, t + 1/fps) at
each sample. Pixel speed is scaled to mm/s by the clip's median hand-box width against a
population hand breadth of 85 mm (the mean of Akkas 2015's 90.4 male / 79.5 female, sex
unknown per clip, disclosed). If no detector box is available the speed sample is `null`
with a reason; if fewer than 60% of a clip's scored frames have a box, the clip's speed
estimate is `status: "low_coverage"` and its speed-path HAL is `null`. **Never mapped from a
region prior.**

**The only pre-registered switch to spectral-primary** fires on a speed-path failure that
does not reference H3: (a) detector coverage below 60% of scored frames on the pilot in
aggregate, or (b) the EPIC-KITCHENS frequency control (D016) fails on the speed path. A switch
is reported as a failure of the speed path, in those words.

**Rationale.** Speed–duty-cycle is the validated automated-HAL lineage (`docs/SURVEY.md` S2);
it needs no exertion boundary and no spectral peak, and it is the input the ACGIH table's
own authors chose when they automated the measurement. Bout frequency would have made every
HAL a systematic under-statement in the direction that flatters the corpus.

**Evidence.** `docs/RED-TEAM.md` A10 (the construct gap), A11, A14, A15 (what the speed path
can get wrong). The rotation-only synthetic in `docs/WAVES.md`'s checklist is the golden test.

**Alternatives rejected.** Letting the pilot choose the path by which HAL median lands
nearer the literature — selects the estimator on H3's own outcome and makes H3 unfalsifiable.
Spectral on the hand-count series — same saturation problem. A learned exertion segmenter —
no labels.

**Reverses if:** an exertion-level label source becomes available, at which point counted
exertion frequency is the direct input and both proxies are demoted.

## D015 — The cluster unit is the composite `factory_id/worker_id`

`worker_id` is numbered *within* factory: `worker_001` exists in all 85 factories
(`../vernier/docs/DECISIONS.md` D072 found this the hard way — a partial manifest held 37
bare ids across 216 real pairs). Clustering over the bare id would pool up to 85 different
people as one cluster and shrink every interval. `cluster_unit` is the literal string
`factory_id/worker_id` and nothing else is accepted.

**Reverses if:** the corpus re-issues globally unique worker identifiers.

## D016 — The negative control is split by corpus and by axis

`vernier` measured manipulation prevalence at Ego4D 0.50–0.53 and EPIC-KITCHENS-100
0.86–0.89 against the factory's 0.92. A single "HAL gap ≥ 1.0" is therefore decided by duty
cycle alone on Ego4D and cannot pass on EPIC at all; it tests the corpus mix, not the
pipeline, and does not test `docs/RED-TEAM.md` A4.

**Decision.** Ego4D is the **duty-cycle control**: factory − Ego4D duty-cycle gap ≥ 0.25 and
HAL gap ≥ 1.0. EPIC-KITCHENS-100 is the **frequency control**: factory − EPIC speed-path HAL
gap ≥ 0.5; the spectral-path gap is reported beside it. The control fails if any
pre-committed gap fails. If EPIC access stays unmet, the frequency control is `UNTESTED` in
those words and A4 stays OPEN.

**Reverses if:** nothing at this corpus set. A third control corpus would be an addition.

## D017 — H5's threshold is a design effect of at least 1.2

`> 1` is near-tautological; `vernier` measured 1.25–1.66 on the same corpus at the same
cluster unit. The prior from the sibling is used, and the threshold is placed where the
sibling's lowest measurement would still clear it by a margin small enough to be a real
test.

**Reverses if:** nothing; a failure is a finding.

## D018 — The main draw is a two-arm conditional design, fixed before the pilot

**Decision.** **Arm A** (H1a passes on the pilot): probe labels, N = 40,000 clips as before.
**Arm B** (H1a fails): H1 is reported FAILED; the main draw is judge-only on **N_B = 200
clips ≈ 150,000 frames** (~750 frames per clip at 4 Hz over ~187 s), stratified over
factories then workers. Arm B supports H2, the negative control and H3. **H4 and H5 are
`UNTESTED` under Arm B**, in those words: 200 clips cannot estimate a between-factory
variance component. The stopping rule names both arms so neither N is chosen after an
interval is seen.

**Cost, from measured sibling rates** (`../vernier/docs/DECISIONS.md` D072 region: $8.56
per 10,000 frames for both prompt variants, ~0.47 frames/s on one container): Arm B ≈ $65
and ~4 days single-container, less with concurrency. An earlier draft of this entry put Arm B
at 8,000 clips; that is ~6 million frames, ~$2,600 and months, and it was not affordable.
The number was corrected before it was pre-registered.

**Pilot gates publish pass/fail only.** The pilot factory is nameable (first in sorted
manifest), so any pilot *value* — an H1 mean absolute difference, an H2 agreement figure —
is a per-factory number and stays in `results/` unpublished. The card carries the verdict.

**Reverses if:** the probe is replaced by a labeller whose fidelity is measured ≥ 0.90, at
which point Arm B is unnecessary and is removed by amendment.

## D019 — Reporting strata with a k-anonymity floor; size terciles only in this version

**Decision.** In addition to the corpus-level aggregate, an `ExposureAggregate` may be
published for a **stratum** iff: ≥ 5 factories, ≥ 50 workers, no single factory contributes
more than 40% of the stratum's workers **or** of its clips, and stratum estimates are
worker-weighted. The only strata defined in v1.1.0 are **factory-size terciles by worker
count**. Sector strata are **not** defined: the per-clip metadata carries no sector field
(`docs/SURVEY.md` found none; `README.md`'s earlier "published client sectors" was
unsupported and is corrected), and a sector with exactly five public clients would name
five companies. A future sector amendment needs a published taxonomy and k ≥ 10.

**Differencing.** One `corpus_rev` per release. Strata are re-derived on any re-pin and
every prior stratum aggregate is withdrawn from the release, never published alongside, so
no two published aggregates differ by fewer than the floor.

**Enforcement.** Schema, not policy: `ExposureAggregate.stratum` is a closed enum, the
definition field may hold only a path under `docs/`, `k_factories`/`k_workers`/
`max_factory_share` are required, and the validator rejects any string anywhere in the
record matching `factory_\d+|worker_\d+`. `docs/ETHICS.md`'s "no per-factory result" becomes
"no result below the floor", which is stricter in the case that matters and permits one
stratum level that a site cannot be identified from.

**Reverses if:** any published stratum is shown to identify a site, at which point strata
are withdrawn and the corpus-level aggregate is the only reporting unit again.

## D020 — Fresh-context review of the W1–W2 branch: 32 findings, and what changed

**Decision.** The review `docs/WAVES.md` requires at the end of every wave ran on
2026-09-05 in a fresh context against the whole branch (`333b167..1f5c2d6`). It returned 32
findings, three blocking. Every one is addressed in the commit that carries this entry, and
the ones that change a frozen document or a schema are listed here so the record is
complete. This entry also names two supersessions the file's own header requires and that
D014 and D019 omitted: **D014 supersedes D005** (spectral is no longer primary) and **D019
supersedes D006** (corpus-level is no longer the only reporting unit).

**Blocking, and fixed.**

1. `scripts/validate.py`'s pre-registration version gate bound the amendment blocks and the
   hash, not the frozen body: a simulated silent edit of H3 with a re-hash and a one-line
   DECISIONS touch passed both gates. The gate now walks the chain — every sentence of each
   prior version that its amendment block does not quote as replaced must still be present
   in the next version — and a test performs the tampering and asserts it is caught. Running
   the new gate on v1.1.0 found **four sentences its own amendment record did not quote**
   (the reporting-unit enforcement sentence, H2's "second half" sentence, and two negative-
   control sentences). They are added to the v1.1.0 block now; the quotes are checked
   against the v1.0.0 blob so the correction cannot itself be wrong.
2. A pilot value could reach the card through `MeasurementClaim.interval` on an H1/H2 claim.
   `pilot_gate` is now a required field, must be `true` exactly for the pilot-gated claim
   ids, and a gated claim with an interval is rejected.
3. The identifier pattern missed the corpus's shard naming (`factory001_worker001_part00`)
   and any capitalisation. It is now `(factory|worker)[_-]?\d{2,}`, case-insensitive, in
   both `models.py` and `validate.py`, and dictionary keys are walked as well as values.

**Schema changes, `contracts/v1.2`.** `corpus_rev` on every record and `label_source` on
every estimate at or above `HALScore` (seams 1 and 2 were prose above the frame level).
`HALScore.hal` is recomputed from the named mapping on construction, `scale_rev` must equal
the mapping's, `out_of_range` is derived, and a zero duty cycle is `status:
"zero_duty_cycle"` rather than mapped through `ln D`. `ExposureAggregate` drops the
redundant `k_*` fields — the floor is on `n_factories`/`n_workers` directly — and splits the
dominance rule into `max_factory_share_workers` and `max_factory_share_clips` because D019
says "or"; the design effect must equal the squared width ratio of the record's own two
intervals within `design_effect_mc_band`; `bootstrap_b` is the literal 10,000; timestamps
must be UTC. The rubric's frozen thresholds — 60 s clip floor, 10% unreadable ceiling, 0.5 s
debounce, 6× peak-power floor — are constants in `models.py` and a status that contradicts
them is rejected. `HandSpeedEstimate.mask_source` is null exactly when no detector ran.
Zero speed or zero frequency is refused on the record, as it already was in the mapping.

**Record corrections.** D015 attributed the "37 bare ids across 216 pairs" finding to
vernier D072; it is in vernier **D071**. D018 and `docs/METHOD.md` called $8.56 "measured";
vernier D066 records $8.56 as the *estimate* and **$9.06** as the real cost, so Arm B is
≈$68, not $65. The README, AGENTS and ETHICS said 2,153 workers; the corpus ships **2,144**
(`../vernier/docs/UPSTREAM-FINDINGS.md` F12) and the published figure is 2,153. LINEAGE
still carried the 0.693/0.8 conflation METHOD had corrected, and said the standards were
`[S]` after SURVEY had opened them. `docs/RUBRIC.md` had been rewritten without a version
bump; it is now v1.1.0 with an amendments list. The EVALS card promised ±10% on the
bootstrap golden test where the test uses 12%; the card now says 12%.

**Pre-registration v1.2.0.** Two substantive changes, each with its reversal here: a
switch to spectral-primary under D014 makes the frequency control `FAILED` and H3 `UNTESTED`
for v1, because the destination path has no thresholded control of its own (the review's
finding 22); and the A14 translation floor is pre-committed at 20% of the corpus median RMS
speed rather than living only in the red team. **Reverses if:** a spectral-path frequency
control is pre-registered with its own threshold in a later amendment.

**Tagging.** `docs/SURVEY.md` S2 rows opened only through their PubMed abstract are
re-tagged `[S]`; the two papers read in full stay `[V]`. The Radwin 2026 cross-domain RMSE
of 0.74 is abstract-sourced and is now cited as such. 100DOH is `[V]` from its repository.

**What the review did not find, and is still true.** No commit on the branch carries an AI
attribution trailer; the ordering holds by ancestry and survives both `--no-ff` and squash
merges; no aggregate can be built with an identifier field, a sub-floor stratum, or a bare
`worker_id` cluster unit.

**Reverses if:** nothing; this is a record.

## D021 — The A14 floor is bounded in HAL, not as a fraction of speed

**Decision.** `docs/PRE-REGISTRATION.md` v1.3.0 replaces "at most **20%** of the corpus
median RMS speed" with "at most **0.25 HAL** at the corpus median RMS speed", and widens what
the floor comprises: the residual left by a **rotation-only** synthetic under the corpus's own
fisheye intrinsics counts toward it alongside the translation-only residual. Supersedes the
A14 pre-commitment D020 added.

**Rationale.** The 20% bound was set without checking what it costs on the mapping it feeds.
It costs a lot. On `akkas-2015-speed-dc` at a 68% duty cycle, a floor at exactly 20% of speed
moves HAL by **0.85 at 400 mm/s and 1.08 at 1000 mm/s, peaking at 1.25 near 700 mm/s** — recomputed from
`src/cyclegraph/exposure/hal.py`, not transcribed. `docs/EVALS_CARD.md` names 0.74 HAL, the
best published third-person system's cross-domain RMSE against observers, as "the honest
prior for how far this port could be off". A pre-committed systematic floor larger than the
instrument's own honest prior bounds nothing: the path could pass A14 and still be wrong by
more than the whole port's expected error. 0.25 HAL corresponds to 4.4–5.8% of speed across
the same band, and is stated in the unit the hypothesis is actually about.

The rotation term is added because the rubric subtracts a **scalar** — the median flow over
the mask complement. Under pure camera rotation optical flow is depth-independent, so a
correct model cancels it exactly; a scalar does not, on a wide lens, because rotational flow
varies radially. That variation is exactly the residual A14 alleges, and a floor defined from
translation alone would omit it. `docs/WAVES.md`'s checklist row ("a rotation-only synthetic
with a static hand yields zero residual within tolerance") remains true only in narrow-field
geometry, where it is a test of the estimator's arithmetic rather than of the attack.

**Timing, which is the point.** This lands before `src/cyclegraph/signal/synthetic.py` exists
and before any residual has been computed. Changing a threshold after measuring the quantity
it bounds is post-hoc; changing it while the quantity is unknown is not. A project whose
argument is that measurements get published without protocols does not get to loosen its own
after seeing the number.

**Evidence.** The HAL costs above are recomputed by `hal_akkas_2015`; the 0.74 prior is
`docs/EVALS_CARD.md`, abstract-sourced and `[S]`, and is not load-bearing for the decision —
any prior in that region gives the same conclusion.

**Alternatives rejected.** Keeping 20% and disclosing the cost: the disclosure would say the
bound admits an error larger than the instrument's stated accuracy, which is a reason to
change the bound, not to annotate it. Bounding in percent-of-speed at a tighter value: the
harm of a speed offset depends on where on the logistic the corpus median sits, so a fixed
percentage is not a fixed amount of harm; HAL is.

**Reverses if:** the corpus median RMS speed lands far enough onto a tail of the Akkas
logistic that 0.25 HAL corresponds to a speed fraction the flow estimator cannot resolve, in
which case the bound is restated with the resolution floor named and the amendment quotes
this one.

## D022 — `hands_visible` is label-sourced; `hand_box_width_px` is detector-sourced

**Decision.** On `FrameSignal`, `hands_visible[i]` comes from the label source and
`hand_box_width_px[i]` from the hand detector. They are never crossed. A detector box on a
frame whose labeller reported `hands_visible: 0` is **dropped and counted**; the count is
published in `docs/BENCHMARK.md`, split by cause.

**Rationale.** `models.py`'s `FrameSignal` validator rejects `manipulation: true` with
`hands_visible: 0`, and rejects a box width where no hand is visible. H2c pre-registers
detector coverage as low as **60%**. If `hands_visible` were derived from the detector, up to
40% of pilot frames would carry `hands_visible: 0`, and every one of those the labeller called
manipulating would be an unconstructible record. The validator permits the reverse — a visible
hand with `hand_box_width_px: null` — which is exactly the shape of a labeller that sees hands
and a detector that misses them. The failure only appears at pilot scale, after the detector
run, which is the most expensive place in W3 to discover it.

**The cost, stated rather than discovered.** Dropping boxes on labeller-says-no-hands frames
makes H2c's coverage depend on label quality. If the probe misses hands, the speed path loses
samples it actually had, and H2c can fail for the labeller's error rather than the detector's
— which would trigger D014's switch to spectral-primary on a false signal. That is why the
drop count is a reported quantity and not a run-log detail: a reader must be able to separate
the two before reading H2c as a statement about the detector. `Detection` carries no
`hands_visible` field, so crossing the two is a type error rather than a runtime surprise.

**Reverses if:** a label source is adopted that does not report a hand count, in which case
`hands_visible` has no source and the field's meaning is re-decided rather than back-filled
from the detector.

## D023 — What absence looks like numerically: zero residual, status precedence, decode denominator

**Decision.** Three operational rules that `docs/RUBRIC.md` states in prose and leaves
unquantified.

1. **An exactly-zero residual inside the hand box is a flow null**, with a reason, not a
   speed of zero. It raises `n_flow_null`.
2. **Status precedence** on `HandSpeedEstimate`, when more than one condition holds:
   `no_detector` > `too_short` > `low_coverage` > `flow_failed` > `ok`.
3. **The decode-failure gate is per pair**, with the per-clip rate reported beside it. A clip
   that fails entirely is `status: "decode_failed"`, counted, never dropped.

**Rationale.** (1) closes a hole in the contract: the validator bars `rms_speed_mm_s <= 0`
under `ok` and bars `flow_failed` unless the null rate exceeds its ceiling, so a clip with
boxes everywhere and a dead flow field had **no legal representation** at all. Reading the
zero as the failure it is gives it one, and is what `docs/RUBRIC.md`'s "flow failure → null
with reason, never zero" already required. The test is `== 0.0` exactly, not a threshold:
nulling small residuals would discard real slow motion and bias the corpus upward.

(2) matters because both `low_coverage` and `flow_failed` can be true at once and the schema
accepts either. Without a fixed order, two runs over the same data disagree about why a clip
was dropped, and the reason is a published quantity.

(3) `docs/METHOD.md` E2 states "below 1%" without a denominator, and per-pair and per-clip
rates differ by the number of pairs in a clip. Choosing after seeing the rate is exactly the
flexibility the pre-registration exists to remove.

**What (1) does not catch, stated because the null rate will be read as a failure rate.**
An exact zero arises from identical or degenerate frames. Motion blur and low light — the
causes `docs/RED-TEAM.md` A15 actually names — make dense flow decay toward small *non-zero*
values, which this rule passes through as real speed. The reported `flow_null_rate` is
therefore a **lower bound on flow failure**, and H2c's 10% ceiling is correspondingly
permissive. A15 stays MITIGATED rather than closed.

**Reverses if:** a flow estimator is adopted that reports its own confidence, at which point
the null test is that confidence rather than an exact zero, and the lower-bound caveat is
replaced by the estimator's own false-negative rate.

## D024 — How the flow estimator will be chosen, fixed before the rates are measured

**Decision.** Farneback on CPU against RAFT-small on GPU, on the **same** 1,000 pilot pairs,
drawn deterministically by seed and spanning at least 20 clips so one dark clip cannot decide
it. The rule, in order:

1. Flow-null rate is primary. An estimator whose null rate exceeds `FLOW_NULL_CEILING` on the
   sample **fails**, whatever its throughput.
2. If both clear it, the lower total pilot cost wins — wall-clock times the instance rate, so
   spot pricing and CPU hours sit on one axis.
3. If neither clears it, that is H2c failing on the flow arm. The spectral path becomes
   primary under D014 and **the switch is reported as a failure of the speed path**.
4. **A tiebreaker that is not a rate.** RAFT-small needs torch, which the `signal` extra does
   not declare; choosing it costs either a declared `pyproject.toml` change with its own
   decision entry or a file-backed flow store and a runner script. Farneback costs nothing
   extra because `opencv-python-headless` is already declared. That asymmetry is written down
   now so it cannot be discovered later as a convenient reason.

The measured table lands in `results/flow_benchmark.json` and in the entry that records the
choice, and carries the median residual each estimator leaves on the A14 rotation synthetic
beside its throughput: an estimator that is fast and rarely nulls but leaves a large
rotational residual is worse for this project, because A14 is the open attack.

**Rationale.** `docs/HANDOFF.md` says to decide this "by measurement, not preference". A
measurement whose decision rule is written afterwards is a preference with a table attached.

**Reverses if:** the chosen estimator's null rate on the full pilot exceeds 10%, which is H2c
and is a re-run against this same rule, not a re-argument of it.

## D025 — The corpus ships one camera calibration, not 2,144; the A14 synthetic uses it

**Decision.** The A14 synthetics are built on the corpus's own lens model rather than an
invented one. The model is recorded here as a corpus constant, and the fact that it *is* a
constant is recorded as a limitation.

**What was found.** `builddotai/Egocentric-10K` at revision
`3e5f87c88c54ce8343865d8e2a8c171f18385a05` ships 2,144 `intrinsics.json` files, one per
worker directory — the same count as the shipped workers (`../vernier/docs/UPSTREAM-FINDINGS.md`
F12). Sixteen of them were drawn at an even stride across the sorted list, landing in sixteen
different factories, and **all sixteen are byte-identical**: 302 bytes, one sha256. The
per-worker calibration is a single calibration replicated.

| Field | Value |
|---|---|
| `model` | `fisheye` |
| `image_width` × `image_height` | 1920 × 1080 |
| `fx`, `fy` | 1030.587009, 1032.815725 |
| `cx`, `cy` | 966.691189, 539.687801 |
| `k1` … `k4` | −0.116554, −0.023589, +0.069364, −0.046334 |

Four radial coefficients, no tangential terms, and the field names and `model` string are
OpenCV's fisheye convention, which is Kannala–Brandt on an equidistant base. That is now `[V]`
from the shipped files rather than inferred from the coefficient count.

**Why it matters twice.** First, it settles the privacy question the synthetic would otherwise
raise: a lens model that is identical for every worker is a property of the corpus, not of a
person, so embedding it in a committed test emits no per-worker value. Second, and less
comfortably, **the corpus has no real per-camera calibration**. Whatever lens-to-lens variation
exists across 2,144 physical cameras is unmodelled and unmeasurable from the release, so the
A14 floor computed from this model is a floor for *the nominal lens*, not for the fleet.
`../vernier/docs/COVERAGE.md` describes the release as shipping "per-worker fisheye
intrinsics"; that is what the files are named and not what they contain, and cyclegraph records
the correction rather than inheriting the phrasing.

**Consequence for A14.** The lens is wide enough for the attack to be real: at `fx` ≈ 1030 on a
1920-pixel width, the horizontal half-angle is on the order of a radian, so rotational flow
varies substantially between image centre and edge and a scalar ego-motion subtraction cannot
cancel it. The rotation residual is therefore measured under this model and counted toward the
floor (D021), and the narrow-field rotation case is retained only as a test of the estimator's
arithmetic.

**Reverses if:** a later release ships genuinely per-worker calibrations, at which point the
floor is recomputed per calibration and its spread reported, or a wider sample of the current
release finds a worker whose `intrinsics.json` differs from these sixteen.

## D026 — The A14 floor, measured: it is a motion budget, not a number, and the budget is tight

**Result.** `scripts/measure_a14_floor.py` computes the apparent RMS hand speed a *static*
hand produces under camera motion alone, after `docs/RUBRIC.md`'s ego-motion subtraction, on
exact geometry under the corpus lens (D025). No optical-flow estimator is in the loop, so this
is a property of the rubric's rule and the lens rather than of any estimator. It is
deterministic: no random number is drawn. The table is `results/a14_translation_floor.json`.

The floor is **linear in camera motion**, so it is not a single number. What is publishable
is the floor per unit of motion, and the motion at which it consumes the whole 0.25 HAL bound
the pre-registration now sets (D021):

| Assumed corpus median speed | Floor budget | Rotation budget | Translation budget |
|---|---|---|---|
| 400 mm/s | 23.0 mm/s | 22.8 °/s | 0.026 m/s |
| 612 mm/s | 26.7 mm/s | 26.5 °/s | 0.031 m/s |
| 800 mm/s | 36.8 mm/s | 36.4 °/s | 0.042 m/s |

**This is uncomfortably tight and is reported as such.** A translation budget of 2.6–4.2 cm/s
is less than ordinary head sway at a workstation, and a rotation budget of 23–36 °/s is less
than an ordinary glance between a bin and a fixture. If the corpus's real ego-motion is
anywhere near those magnitudes for a material share of samples, the floor alone consumes the
pre-registered bound and A14 **lands**: the speed path would then be reported with the floor
subtracted and the subtraction disclosed, exactly as the red-team entry says.

**Both terms are real, and a translation-only test would have found only one.** At 30 °/s the
rotation floor is 29.9 mm/s — the same order as the translation floor at 3 cm/s — because the
scalar ego-motion estimate cannot cancel a rotational field that varies by a factor of two
across this lens. Under the long-lens control the same rotation leaves under 1% of raw flow.
D021 widened the floor to include this term before it was measured; the measurement is why
that mattered.

**What is not settled, and cannot be at W3.** The corpus's own ego-motion distribution. This
table gives the floor for an assumed motion, not the floor, and the pre-registered bound is
evaluated at W7 against the measured corpus median speed. The honest W3 claim is that the
floor is characterised and its budget published, not that A14 is retired.

**Reverses if:** measured corpus ego-motion turns out to sit well inside the budget, in which
case the floor is a disclosed limitation rather than a correction; or the ego-motion rule is
replaced by a fitted rotational model, which would cancel the rotation term and is a change to
`docs/RUBRIC.md` requiring its own amendment.

## D027 — E1 gate: the manifest reconciles, and the vendor's worker count is wrong by nine

**Result.** `scripts/build_clip_manifest.py --all` indexed all 19,495 shards at revision
`3e5f87c88c54ce8343865d8e2a8c171f18385a05` by ranged header reads, downloading no shard, and
found **192,903 clips, 2,144 distinct `factory_id/worker_id` pairs, 85 factories and 10,000.13
recorded hours**.

| Source | Factories | Clips | Workers | Verdict |
|---|---|---|---|---|
| Vendor dataset card | 85 | 192,900 | 2,153 | clips +3, **workers −9** |
| `../vernier` F12 scan | 85 | 192,903 | 2,144 | **reconciles exactly** |
| cyclegraph, this scan | 85 | 192,903 | 2,144 | — |

**Why three sources and not one.** A gate against the vendor's card alone would have failed on
a discrepancy the card itself is wrong about. A gate against the sibling alone would have
inherited whatever the sibling got wrong. Two independently written scans, in different
repositories, agreeing to the clip is the actual evidence; the vendor gap is then a finding
rather than a scan defect. `../vernier/docs/UPSTREAM-FINDINGS.md` F12 reported the −9 gap from
its own scan and this confirms it rather than repeating it.

The duration reconciles to 0.001% of the published "10,000 hours", which is what makes the
worker gap legible: a scan that had missed workers would have missed their hours too.

**Consequence.** 2,144 is the cluster count every interval in this project is computed over,
and 2,153 is the number the vendor's card and much of the surrounding literature would use.
`README.md` already carries 2,144 with F12 cited; this entry is the independent confirmation.

**A note on the scan itself.** Eleven shards failed on the first pass with connection resets
and read timeouts, and the run reported itself `NOT AUTHORITATIVE` rather than publishing a
short count. Re-running picked up exactly those eleven and the totals closed. A scan that had
silently dropped them would have reported 192,794 clips and disagreed with both sources for a
reason having nothing to do with the corpus.

**Reverses if:** the corpus is re-pinned, at which point every count is recomputed and every
stored record's `corpus_rev` makes the old ones unpoolable rather than merely stale.

## D028 — The flow benchmark: Farneback measured, and the decision stays OPEN

**Result.** `scripts/bench_flow.py` ran Farneback over 192 real pilot pairs drawn from 12
clips at seed 777, decoded at 480×270: **116.9 pairs/s on CPU, flow-null rate 0.000**, which
clears `FLOW_NULL_CEILING` with the whole margin. `results/flow_benchmark.json` carries the
table. The measured throughput is more than twice `docs/METHOD.md` E3's ~50 pairs/s estimate,
at this frame size.

**The decision is not taken, and that is the rule working rather than failing.** D024 fixed a
comparison between two arms before either was measured, and RAFT-small has not been measured:
torch is importable on this machine but is declared in no extra, no RAFT weights are present,
and the throughput arm is meaningless without the GPU `docs/REPRODUCTION.md` specifies. So
`decision_taken` is `false` in the artifact and `flow_method` on every record produced so far
names Farneback as *what ran*, not as *what was chosen*.

Recording one arm's rates and calling the decision made is precisely the
preference-with-a-table-attached D024 exists to prevent. The temptation is real: Farneback's
null rate is zero, its dependency is already declared, and the tiebreaker in D024(5) favours
it. That is an argument for expecting it to win, not for recording that it did.

**What would close it.** RAFT-small on a `g5.xlarge` over the same 192 seeded pairs, giving
the null rate and the pairs/s that D024(2) and D024(3) compare. Until then the speed path runs
on Farneback and says so.

**One thing the benchmark did settle.** A zero null rate over 192 real pairs is evidence that
the `== 0.0` detector almost never fires on real footage, which is the limitation D023 already
stated in the abstract: real frames are textured enough that even a bad estimate returns
something. The null rate is a lower bound on flow failure, and on this evidence a loose one.

**Reverses if:** RAFT-small is measured and either fails the null-rate bound or wins on cost,
at which point this entry is superseded by the one that records the comparison.

## D029 — W3's fresh-context review: what it covered, and what it did not

**Status: partial, and recorded as partial.** `docs/WAVES.md` requires a fresh-context review
at the end of every wave and says "a re-read in the same context is not a review". A fresh
context was given the branch diff, `CONTRACTS.md`, `docs/ARCHITECTURE.md`'s seams,
`docs/RUBRIC.md` and the checklist, and deliberately not the author's account. It returned two
findings and then stalled before writing a full report; a second, tighter pass stalled the
same way. The remainder was checked by the author, which is **weaker by construction** and is
labelled so rather than presented as an independent result.

**Found independently, and both real.**

1. **`make typecheck` was failing, and had been for several commits.** Three `mypy --strict`
   errors in the test suite: two `type: ignore` comments made unused when
   `opencv-python-headless` brought cv2's own stubs with it, and a `func-returns-value` on a
   `DeadFlow` stub annotated `-> None`. Fixed. **Worth recording is how it stayed hidden:**
   the author verified each commit with `make validate 2>&1 | grep -E "…|Success"`, and
   mypy's failure prints no line matching that filter, so the signal was the *absence* of a
   line rather than the presence of one. A filter that can only show success is not a check.
2. **The A14 generator survives mutation.** The reviewer built its own mutation harness and
   confirmed that a generator which loses the fisheye, or loses the two-plane depth split, is
   caught by the existing tests. That was the question the A14 design most needed answered
   from outside, since a degenerate generator would have made the speed path look clean.

**Checked by the author afterwards, and therefore weaker evidence.**

- *Numbers against artifacts.* Every figure quoted in D026, D027 and D028 was re-read from
  `results/a14_translation_floor.json`, `results/decode_probe.json` and
  `results/flow_benchmark.json`. They match.
- *Fabrication paths.* Six adversarial probes: a region prior in a detections file is refused
  on load; an unwritten instant returns `manipulation: None`, never `False`; a failed flow and
  an exactly-zero residual both return `None` with a reason; a null `mask_source` yields
  `no_detector` with no speed; a label row without `label_source` is refused. All closed.
- *Sampling arithmetic.* Brute-forced against a loop over 8,572 `(duration, fps)` pairs: zero
  mismatches, and the naive `floor(duration·fps)` is confirmed off by one at every exact
  integer boundary.
- *Pilot leakage.* Every `print` in `scripts/` was audited. Counts are printed only inside the
  corpus-level branch; the pilot branch prints gate verdicts. Failed **shard paths** are
  printed as operational diagnostics so a scan can be retried — those name a worker directory,
  and the judgement recorded here is that a path needed to resume a read is not a measurement
  and not a published number. A reviewer who disagrees should say so.

**A finding the author raises against the author's own work.** Two test thresholds --
`CORPUS_NONUNIFORMITY_CV = 0.10` against a measured 0.19, and `CORPUS_ROTATION_FRACTION = 0.05`
against a measured 0.127 -- are stated as "the floor a near-uniform field could not clear"
rather than derived from an independent bound the way their narrow-lens counterparts are. They
discriminate correctly, because a degenerate generator gives approximately zero, but the
specific value is a choice and not a derivation. They should be re-derived from the lens
geometry.

**What is still owed before W3 closes.** A completed fresh-context review covering contract
fidelity and test quality across the whole branch. The two items above are not that.

**Reverses if:** a completed independent review finds anything the author's own pass missed,
which is the outcome this entry exists to leave room for.

## D030 — W3's fresh-context review, completed: five findings, two blocking, all addressed

**Supersedes D029's "partial" status.** A third fresh context, given a narrow scope (contract
fidelity and test quality), a hard budget of 15 tool calls and an instruction to report rather
than keep investigating, returned a complete report in 11 calls. The two earlier attempts had
stalled by investigating without reporting; the fix was scope and a budget, which is worth
recording because the review step is otherwise easy to declare done on an empty result.

**Finding 1, blocking: the speed path's only statistical output had no golden case.**
`rms_speed_mm_s` is the number `HandSpeedEstimate` exists to carry and nothing asserted a value
for it — the only assertion on the field was that it was `None`. The reviewer proved it by
mutation rather than by inspection: deleting the pixel-to-millimetre scaling outright left
`tests/test_hand_speed.py` at **17 passed**, and swapping `np.median` for `np.mean` in
`ego_motion` and in the box-width statistic left **26 passed** across two files. The cause was
a fixture that gave every sample the same speed and the same box width, where RMS, mean, median
and max all coincide.

Fixed with a hand-computable case: speeds `(300, 400, 1200)` px/s and widths `(100, 209, 400)`
px give a median width of 209, an RMS of 750.5553 px/s and therefore
`750.5553 x 85 / 209 = 305.2498` mm/s. Three further tests separate RMS from mean, median from
mean in the ego-motion estimate (on a deliberately skewed background, which is the fisheye case
the rubric's median exists to defend against), and median from first-or-largest in the width.
Re-run under the same mutations: **A now fails 2 tests, B fails 3, C — substituting a mean for
the RMS — fails 2.** The reviewer's own worked example gave 741.62 px/s and 301.6 mm/s; those
figures are wrong and the values above are recomputed here.

**Finding 2, blocking: `build_frame_signal` silently voided detector measurements.** Under
`hand_mask_source="none"` it replaced every `hand_box_width_px` with `None`, in a module whose
own docstring promises it repairs nothing silently. A caller that mis-wired the mask source
while a detection store was loaded would have produced a record that validated, kept
`status: "ok"`, and understated H2c's detector coverage with no trace anywhere. It now raises.

**Finding 3, non-blocking: the manifest dropped rows with no count and no reason.** A sidecar
with no sibling media, or one too large to be a sidecar, was skipped silently; a truncated or
corrupt tar header ended the walk with a bare `return`, making a partial member list
indistinguishable from a complete one. `clip_records_from_shard` now returns `ShardContents`
carrying `orphan_sidecars` and `oversized_sidecars`, and a malformed header raises
`ShardReadError` — which is what the eleven shards that failed the first corpus pass should
have done rather than quietly shortening the manifest (D027).

**Finding 4, non-blocking:** a dead conditional in the `HandSpeedEstimate` constructor whose
branches were identical. Collapsed.

**Finding 5: the reviewer disputed the author's own self-report, and was right.** D029 flagged
`CORPUS_NONUNIFORMITY_CV = 0.10` and `CORPUS_ROTATION_FRACTION = 0.05` as possibly tuned. Measured,
they sit 1.9x and 2.5x clear of their observations (0.1909 and 0.1266) while their long-lens
controls sit 59x and 24x the other way, so neither is an observation rounded — they survive a
2x shift in either direction and still separate the two lenses. What was actually wrong was the
**provenance claimed in the comments**: one derived a sec^2 bound of ~5% and then asserted 1%,
another cited a grid spacing of 0.06 px and asserted 1e-3, and both used O(h) reasoning for an
O(h^2) interpolation error. Four comments are rewritten to state what these constants are —
one-sided separation bounds with their measured margins — rather than asserting derivations
that do not produce them.

**Reverses if:** a later review finds the speed path's golden case still admits a mutation the
three above do not cover, in which case the fixture is extended rather than the finding
re-argued.

## D031 — `FrameSignal` cannot say "this stage did not run", and that is why W3 writes no pilot records

**Found by trying to satisfy the requirement honestly rather than by argument.** W3's exit
condition asks for `FrameSignal` and `HandSpeedEstimate` written for the pilot factory. The
hand detector and the manipulation labeller have not run (`docs/HANDOFF.md`), so the question
is whether a truthful record can be written anyway. The two records differ, and the difference
is a contract defect.

**`HandSpeedEstimate` can.** `status: "no_detector"` with `mask_source: null`,
`rms_speed_mm_s: null` and a reason is exactly the shape for "no detector ran on this clip",
and it constructs. The contract anticipated this case.

**`FrameSignal` cannot.** Its status is `Literal["ok", "too_short", "no_labels",
"decode_failed"]` and none of them is true of a clip whose signal stage was never attempted:

| Status | What writing it would assert | True here |
|---|---|---|
| `no_labels` | labelling ran and more than 10% of frames were unreadable | No — nothing ran |
| `decode_failed` | the decoder was run and failed | No — it was not run |
| `too_short` | the clip is under the 60 s floor | No |
| `ok` | the series is usable | Rejected by the validator |

Three of the four construct without complaint, which is the dangerous part: a pipeline that
wanted to report progress could write `no_labels` across the pilot and every record would
validate, while asserting that a labeller ran and found nothing. That is the same class of
error as reading an unwritten instant as a negative (D022) — an absence dressed as a
measurement — one level up, at the record rather than the field.

**Consequence, and it is the reason the wave ends where it does.** W3 writes no pilot records.
Writing only the half that can be honest would be worse than writing none, because a directory
holding `hand_speed.jsonl` and no `frame_signal.jsonl` reads as a pipeline that partly
succeeded rather than one that has not been run. `scripts/build_signal.py` exits 2 and names
the missing stages instead.

**What would fix the contract.** A fifth status — `not_attempted`, or a nullable `status` with
a required reason — so that "this stage has not run" is a value like every other absence in
this schema. That is a `CONTRACTS.md` change with a version bump and it is deliberately **not**
made here: it should land with the labeller work that makes it exercisable, not be added
speculatively at the end of a wave to make an unmet condition look met.

**Reverses if:** the labeller and detector run, at which point the pilot's records carry real
statuses and this entry describes a gap that no longer blocks anything — though the missing
status remains a real defect for any future stage that has not yet run.

## D032 — `not_attempted` lands after all, and the pilot's records are written

**Supersedes D031's decision not to change the contract.** D031 identified that `FrameSignal`
could not express "this stage has not run" and declined to add the status, on the grounds that
widening a schema at a wave boundary to make an unmet condition look met is the move this
project exists to argue against. That reasoning was about doing it unilaterally to clear a
gate. Asked directly, with the gap and its cost stated, the author of the project decided the
status should land. Recorded here because the reversal is a decision, not a drift.

**What changed.** `CONTRACTS.md` is at `contracts/v1.3`. `FrameSignal.status` gains
`not_attempted`, and `label_source`, `label_rev` and `prompt_variant` become null **exactly**
under that status — a second gap D031 did not name, since an un-run stage has no true value
for any of the three either. The validator enforces the biconditional in both directions, so
seam 2 is preserved rather than relaxed: a record claiming any label still carries full
provenance, and this is the one shape that claims none. Under `not_attempted` every series
entry is null, `n_unreadable` equals `n_frames`, and `hand_mask_source` and `flow_method` are
`"none"`.

**What was written.** `scripts/build_signal.py --record-not-attempted` writes both records for
every clip in the pilot manifest, from the manifest alone. It decodes nothing, runs no model,
and produces no exposure value. `FrameSignal` carries `not_attempted`; `HandSpeedEstimate`
carries `no_detector`, which the contract already had. `n_frames` and `n_samples` are the
instant counts `corpus/sampling.py` plans, which are facts about the clip's duration rather
than measurements of it.

**One judgement inside it.** `too_short` is *not* used for short clips in this mode, even
though the duration alone would justify it. `too_short` is a determination the signal stage
makes when it runs; this stage has not run, and asserting a determination nobody made is the
error D031 was about. Every un-run clip is `not_attempted` regardless of duration.

**What this does not do.** It produces no hand box, no label, no duty cycle, no speed and no
HAL. The detector and the labeller remain W3's blocking dependencies and `make signal` without
the flag still exits 2 rather than substituting anything. The records say the pipeline has been
built and pointed at the pilot, and nothing more than that.

**Reverses if:** the status is ever used to carry a value — a record at `not_attempted` with
anything non-null beyond its identity and counts — at which point the validator's biconditional
has been weakened and the entry that weakens it supersedes this one.

## D033 — The 6x peak-power floor does not discriminate: white noise clears it

**Found by running the estimator on noise before running it on the corpus.** `docs/RUBRIC.md`
makes a `FrequencyEstimate` `resolvable` when its spectral peak exceeds **6x the median power
of the rest of the spectrum**. Measured against synthetic white noise at 4 Hz, with 40 seeded
trials per duration:

| Clip duration | Periodogram bins | Predicted noise ratio, ln(N)/ln 2 | Measured median | Share reported `resolvable` |
|---|---|---|---|---|
| 60 s | 120 | 6.91 | 7.81 | **72%** |
| 180 s | 360 | 8.49 | 8.89 | **100%** |
| 433 s | 866 | 9.76 | 9.89 | **100%** |
| 1200 s | 2400 | 11.23 | 11.96 | **100%** |

The corpus's observed clip durations are 180, 433 and 1200 s
(`../vernier/docs/DECISIONS.md` D071), so **an unstructured series is reported resolvable
essentially always**, and H2b — "at least 70% of pilot clips are `resolvable`" — can be
satisfied by a corpus containing no repetition whatever.

**Why, and why it was predictable.** The periodogram of white noise is exponentially
distributed per bin, so the ratio of the maximum to the median grows like `ln(N)/ln 2` in the
number of bins `N`, and `N` grows with clip length. A fixed multiplicative floor therefore
gets *easier* to clear the longer the clip. The measurement tracks the prediction to within
about 13% at every duration, which is what makes this a property of the statistic rather than
an artefact of one implementation.

**What this is not.** It is not a defect in `src/cyclegraph/cycles/spectral.py`, which
implements the rubric's sentence faithfully, and it is not `docs/RED-TEAM.md` A12. A12
anticipated H2b **failing** by construction on a saturated series; this is the opposite and
worse failure — H2b **passing** by construction, which would look like a result.

It is the same class of error as the design-effect ambiguity that made a sibling project's
equivalent hypothesis unfalsifiable and that `docs/PRE-REGISTRATION.md` H5 was written to
avoid: a threshold stated in units that do not mean what the sentence assumes they mean.

**Timing.** This is measured on synthetic noise, before any corpus clip has been scored
spectrally, which is the only point at which the threshold can be changed without it being
post-hoc — the same position D021 was in for the A14 floor.

**Status: OPEN, and deliberately not fixed here.** `PEAK_POWER_FLOOR` is frozen in
`docs/RUBRIC.md` and referenced by `docs/PRE-REGISTRATION.md` H2b, so changing it is an
amendment to both and is the project author's decision rather than the implementer's. The
estimator keeps the rubric's rule, `tests/test_cycles.py` pins the defect with an assertion
that a later amendment must deliberately change, and no corpus spectral estimate has been
produced.

**Candidate fixes, for whoever takes the decision.** A floor that scales with bin count
(`c · ln(N)`); the Lomb-Scargle false-alarm probability, which is the standard significance
test for exactly this and is bin-count aware by construction; or a fixed frequency grid so `N`
does not vary with clip length, which makes a constant floor meaningful again but discards
resolution on long clips.

**Reverses if:** nothing — this is a measurement. The amendment that acts on it supersedes it.

## D034 — The resolvability floor is derived from the noise null, not chosen

**Acts on D033**, which measured that the rubric's fixed 6× peak-power floor was cleared by
white noise on 72% of 60 s clips and 100% of clips at every duration the corpus actually
contains. `docs/RUBRIC.md` is at v1.2.0 and `docs/PRE-REGISTRATION.md` at v1.4.0.

**The rule.** A `FrequencyEstimate` is `resolvable` when its peak-to-median ratio exceeds the
value white noise of the same length would exceed only **5%** of the time:

    floor(N) = −ln(1 − 0.95^(1/N)) / ln 2

for a periodogram of `N` bins. Periodogram bins of noise are exponentially distributed, so the
median is `ln 2` and the maximum of `N` of them satisfies `P(max < x) = (1 − e^−x)^N`;
inverting at the 95th percentile and dividing by the median gives the floor. Nothing here is
fitted or chosen except the false-alarm rate, which is one interpretable number rather than a
multiplier whose meaning changed with clip length.

| Clip duration | Bins | Old floor | Derived floor | Noise reported `resolvable`, old → new |
|---|---|---|---|---|
| 60 s | 120 | 6.0 | 11.19 | 72% → 13% |
| 180 s | 360 | 6.0 | 12.78 | 100% → 5% |
| 433 s | 866 | 6.0 | 14.04 | 100% → 5% |
| 1200 s | 2400 | 6.0 | 15.51 | — |

**It rejects noise without rejecting signal.** A 0.25 Hz square wave clears its own floor by
more than three orders of magnitude at every corpus clip length, so the correction costs no
real detection.

**Where it is still loose, stated rather than found later.** At 60 s the measured false-alarm
rate is 13% against a nominal 5%: the exponential null is optimistic for the shortest series,
where there are fewer independent bins and the binary signal is furthest from the Gaussian
assumption behind it. The corpus's shortest clip is 62.3 s and **0.67% of its 192,903 clips
are under 180 s**, so this affects a fraction of a percent of the corpus and is disclosed
rather than corrected with a second fudge.

**The floor is recorded on every record.** It varies with clip length, so `FrequencyEstimate`
gains `resolvability_floor` (`contracts/v1.4`) and the validator checks the peak against the
record's own floor rather than a global. This is the rule `ExertionSegment.min_duration_s`
already followed and for the same reason: `resolvable` is a function of the floor and a reader
must be able to see which one was applied. `PEAK_POWER_FLOOR = 6.0` stays in `models.py`,
superseded but not deleted, because it is what any record written under rubric v1.1.0 was
judged against.

**Timing.** Amended after running the estimator on synthetic noise and before running it on a
single corpus clip — the same position D021 took for the A14 bound. The test that pinned
D033's defect now asserts the fix, so the amendment had to change it deliberately rather than
silently passing.

**Reverses if:** the false-alarm rate is shown to be materially wrong for binary series at
these lengths, in which case the null is calibrated by simulation per bin count rather than
taken from the exponential approximation, and the floor is recomputed from that.

## D035 — 100DOH builds on current hardware; the weights are what block the pilot

**The question this answers.** `docs/METHOD.md` E3 names 100DOH as the detector and
`scripts/detectors/doh100.py` called it the project's single largest unverified dependency:
the released model is a Faster R-CNN with custom CUDA ops written against torch 1.x, and no
current GPU AMI ships a torch that old. Whether it builds at all decided whether W3's remaining
cost was hours or weeks, so it was measured rather than argued about.

**Measured, on a real instance.** `g5.xlarge` (A10G 23 GB, driver 580.126.09), Deep Learning
OSS Nvidia Driver AMI GPU PyTorch 2.7 Ubuntu 22.04 (`ami-012ba162b9cd2729c`), torch 2.7.0+cu128,
torchvision 0.22.0, CUDA 12.8. **The ops compile**, producing `model/_C.*.so` linked against
`libtorch_cuda`, after an eight-file patch now committed as
`scripts/detectors/patch_doh100.py`.

The patch is entirely one deprecation: `Tensor.type()` used to return a
`DeprecatedTypeProperties` that could be passed to `AT_DISPATCH_FLOATING_TYPES` and asked
`.is_cuda()`. Torch 2 wants `scalar_type()` for the first and `is_cuda()` on the tensor for the
second. Without it the build stops at `cannot convert 'const at::DeprecatedTypeProperties' to
'c10::ScalarType'`. **No model logic and no numerics change**, which matters: a port that
altered the detector would make `mask_source: "100doh"` a claim about a model nobody published.

The upstream repository had already commented out its `THC/*` includes, so that generation of
breakage was fixed by its maintainers and only the dispatch API remained.

**What now blocks the pilot is distribution, not compute.** `faster_rcnn_1_8_132028.pth` is
published through a Google Drive link that refuses automated download — `gdown` reports the
file cannot be fetched — the lab's own host returns nothing for the obvious paths, and a
Hugging Face search for a mirror returns no models. The build is solved and the weights are
not, which is the opposite of the risk this entry set out to test.

**Cost of finding out.** One on-demand `g5.xlarge` for about 41 minutes, roughly $0.70. Spot
was attempted first and had no capacity in two availability zones; for a probe this short the
on-demand premium was smaller than another round of capacity hunting. The instance carried a
`shutdown -h +90` from first boot so that a forgotten session could not outlive the experiment,
and it was terminated explicitly along with its security group.

**Not measured, and still an estimate.** The detector's frame rate. `docs/METHOD.md` E3's
~20 frames/s is unverified because inference needs the weights; `scripts/run_detector.py --smoke`
exists to measure it in the same session that first loads them.

**Reverses if:** a maintained fork or a mirrored checkpoint appears, at which point the patch
may be unnecessary and this entry's build instructions are superseded rather than merely dated.

## D036 — The torch 2 fix ships as a script, not a diff, and D035's citation was corrected

**Decision.** The change D035 measured is committed as `scripts/detectors/patch_doh100.py`, a
substitution script, rather than as the `git diff` it was originally captured as.

**Why not a diff.** Two reasons, and the second is the one that decided it. A diff carries line
numbers and context, so it rots as soon as upstream moves a line, whereas the change here is two
mechanical string substitutions that are version-independent and idempotent — a half-finished
instance can simply re-run it. And the captured diff carried upstream's own
placeholder comments through as unchanged context lines, which `make check-placeholders`
correctly refused: the gate exists to stop
this project shipping placeholders, and the honest fix is not to add a third exclusion to a list
whose own comment warns that a third exclusion would be the loophole.

**The correction, stated rather than made silently.** D035 cited the artifact by its original
filename in two places and those citations were edited to the new one. `docs/DECISIONS.md`'s
header says entries are never edited, and this is the exception being declared rather than
taken: what changed is a filename in a record of a measurement, not the measurement, the
reasoning, or the conclusion. The cited-path gate would otherwise fail on a file that no longer
exists, which is the gate working. No other word of D035 is touched.

**Reverses if:** upstream adopts the fix, at which point the script prints "nothing to patch"
and both it and D035's build instructions become historical.

## D037 — 100DOH's published weights are gone; EgoHOS's are not

**Checked, not assumed.** `docs/METHOD.md` E3 names 100DOH as the detector and
`docs/SURVEY.md` tags it `[V]` from its repository. The code is still there and, per D035,
still builds. **The weights are not.**

| Artifact | Source the paper publishes | Result |
|---|---|---|
| `faster_rcnn_1_8_132028.pth` (handobj_100K+ego) | Google Drive `1H2tWsZkS7tDF8q1-jdjx6V9XrK25EDbE` | **HTTP 404** |
| `faster_rcnn_1_8_89999.pth` (handobj_100K) | Google Drive `166IM6CXA32f9L6V7-EMd9m8gin6TFpim` | **HTTP 404** |
| EgoHOS checkpoints | Google Drive `1DEJBeQ3cR1q7cjjzwDUIQVSoptT-y9U7`, via `download_checkpoints.sh` | **HTTP 200** |

Both 100DOH ids fail, so this is not one broken link. The upstream README still advertises
them unchanged and carries no deprecation notice, so the loss is silent rather than announced.
No mirror was found: Hugging Face has no copy of either checkpoint — its one near hit,
`ThompsonC21/100DOH-TinyExplorer-Tuned-hand-detection`, is a fine-tune on infant head-camera
data and is a **different model**, so using it and writing `mask_source: "100doh"` would be a
claim about weights nobody published. Two downstream repositories that use 100DOH
(`idejie/ego_hand_detecor`, `nripstein/Thesis-100-DOH`) both redirect to the same dead links.

**The `[V]` tag stays true and is now narrower.** `docs/SURVEY.md` verified the *repository*
and its training description; both still hold. What has changed is that a reader cannot obtain
the model those claims are about.

**This breaks a promise `docs/REPRODUCTION.md` makes**, independently of which detector the
project ends up using: "if this document does not let a stranger obtain commensurable numbers,
the project has failed on its own terms." A pipeline whose primary detector cannot be
downloaded does not let a stranger do anything. That is now true of 100DOH whatever else is
decided, and it is a coverage gap rather than a task.

**The fallback exists but its trigger has not fired.** `docs/METHOD.md` names EgoHOS as the
fallback "if 100DOH's coverage fails H2c", and `CONTRACTS.md` already admits
`mask_source: "egohos"`. Coverage has not failed H2c; nothing has been measured at all. So
switching is a different decision from the one METHOD anticipated and needs its own reason on
the record rather than borrowing that one.

**And it is not a drop-in.** EgoHOS is *segmentation*, and `docs/RUBRIC.md` scales pixel speed
to mm/s by "the clip's median detected **box** width". A width derived from a mask is not the
same quantity as a detector's box width — masks trace the hand's outline where a box bounds
it, so the two differ by a factor that depends on hand pose. Adopting EgoHOS therefore
requires deciding what `hand_box_width_px` means for a mask and saying so in the rubric, not
just changing an enum value.

**Correction, 2026-09-06.** The table above calls
`1DEJBeQ3cR1q7cjjzwDUIQVSoptT-y9U7` a folder. It is a **file** id -- EgoHOS's
`download_checkpoints.sh` passes it to `gdown` as `drive.google.com/file/d/<id>`, and it is a
single `work_dirs.zip`. Probed as a folder it returns 404, which is a property of the URL form
and not of the artifact; a later reader re-checking availability that way would wrongly
conclude EgoHOS had gone the same way as 100DOH. Re-probed 2026-09-06 in the file form, with
the 100DOH ids as a control on the identical probe: EgoHOS returns Drive's large-file
confirmation page, both 100DOH ids return **404**. The entry's finding is unchanged; only the
link's description was wrong.

**Reverses if:** the authors restore the files, a mirror surfaces, or the weights arrive by
another route, at which point 100DOH is used as `docs/METHOD.md` specifies and this entry
records an outage rather than a redirection.

## D038 — The labeller is two linear heads over one frozen backbone, and one of them is inherited

**Decision.** `docs/METHOD.md` E3's cheap probe is implemented as a `facebook/dinov2-small`
backbone, frozen, with two linear heads over the same features: a **manipulation** head fitted
here, and `../vernier`'s trained **hand-count** head reused unchanged. The training labels are
vernier's 29,400 stored `gemini-2.5-flash` P0b judge responses. No judge call is re-paid and no
backbone is fine-tuned.

**Why two heads and not one.** `CONTRACTS.md` makes `manipulation` and `hands_visible` null
together or not at all, and rejects `manipulation: true` with `hands_visible: 0`. A
manipulation-only probe therefore cannot write a legal record without inventing a hand count,
and inventing one to satisfy a schema is the failure this project keeps naming. Vernier's head
already predicts exactly that field, for exactly that corpus, with its fidelity published as a
negative result — reusing it costs one matrix multiply per frame and re-fitting it would be
rebuilding something already measured and already disclosed.

**Vernier's *trained* probe is not reused for manipulation, and that was checked rather than
assumed.** It predicts `hands_visible` — a three-class head, 384 inputs — because that was
vernier's own hypothesis. Its weights carry no information about the manipulation column. What
is inherited is the labels, the features, and the shape of the method.

**Measured fidelity of the manipulation head**, five-fold stratified cross-validation over the
750 frames that have both features and labels (`results/probe_fidelity.json`):

| | |
|---|---|
| Accuracy | **0.8547** |
| Majority-class baseline | 0.7747 |
| Balanced accuracy | 0.7845 |
| Aggregate prevalence, judge vs probe | 0.7747 vs 0.7840 |

Accuracy is never reported here without the baseline beside it: on a corpus where three frames
in four are manipulating, a head that always answered "yes" would score 0.775 and look
respectable. It beats that, and by less than it first appears.

**What the last row is not.** It is **not** H1a. H1a's statistic is the *per-clip* mean
absolute difference in duty cycle between two label sources, and errors cancel across a pooled
sample in a way they do not within a clip, so a 0.009 aggregate gap says almost nothing about a
per-clip one. It cannot be computed from these frames at all: they are evaluation-release
frames, whose `frame_id` carries no clip linkage (D011). **H1a is answerable only by running
two labellers over raw-release pilot clips**, which is what W4 is.

**Where the two heads contradict each other, the frame is unreadable.** `manipulation: true`
with `hands_visible: 0` is a real disagreement between two heads, not a schema inconvenience.
Those frames are written `null` with a reason and counted, never repaired toward whichever
answer would keep them — the rule D022 sets for a detector and a labeller disagreeing, applied
to two heads of one labeller. The rate is a reported gate.

**The domain step, stated.** The heads are fitted on evaluation-release frames and applied to
raw-release clips. Same corpus, same cameras, same vendor pipeline, but not the same frames,
and nothing here measures the gap. It is a disclosed assumption rather than a validated one.

**Reverses if:** H1a fails on the pilot, which selects Arm B and the judge-only draw (D018) —
this probe is then reported as the biased labeller H1 was written to catch, not patched.

## D039 — H2 is reported FAILED: the spectral path finds drift, not bouts

**Result, on the pilot, with the probe as the label source.** H2a **FAILED** and H2b passed.
The verdicts are the publishable part; the values stay in `results/pilot/` (D018).

**What failed.** Spectral bout frequency and transition-counting disagree by far more than
H2a's 20% relative bound, on almost every clip where both resolve, and in one direction:
spectral is roughly a sixtieth of transition-counting. The spectral estimate is not a noisy
version of the same quantity — it is a different quantity.

**Why, diagnosed rather than guessed.** The great majority of resolved spectral peaks sit
**below 0.05 Hz** — slower than the slowest cycle `docs/RUBRIC.md`'s own reasoning
contemplates, since its 60 s clip floor is justified as "three cycles at 0.05 Hz, a 20 s
period". Those peaks clear the resolvability floor comfortably. They are tall and they are in
the wrong band: on a manipulation series that is mostly `true`, the dominant spectral content
is the slow drift of gap density across the clip, not the rate of bouts.

**This is `docs/RED-TEAM.md` A12's mechanism with a different symptom, and the difference
matters.** A12 predicted that a saturated series would have *no* spectral peak and that H2b
would fail by construction. What happened is worse: the saturated series has a perfectly good
peak, H2b **passes**, and the number is meaningless. A12 anticipated a gate that would fail
loudly; the real failure mode was a gate that succeeds quietly. **Resolvability tests whether
a peak is tall, never whether it is where a bout could be.**

**H2a is what caught it.** `docs/DECISIONS.md` D005 introduced transition-counting as the
cross-check and D014 demoted the spectral path beneath it; H2a exists precisely to compare two
estimators of one quantity. It did its job on the first real data it saw. A project that had
run only the spectral path would have published a bout frequency two orders of magnitude too
low, with a resolvability flag saying it was fine.

**Not amended, deliberately.** The obvious fix — restrict the search grid to frequencies at or
above the rubric's own 0.05 Hz, or three cycles per clip — follows the rubric's stated logic
and would very likely rescue H2a. **It is not being applied, because the result has now been
seen.** D021 and D034 changed thresholds while the quantities they bound were still unmeasured;
this one is measured, and changing the method now to make a failed hypothesis pass is the exact
move the pre-registration exists to prevent. H2 stands FAILED and the fix, if it is made, is a
new pre-registration for a later version, applied to data this one did not decide.

**What this does not touch.** The speed path. D014 makes hand speed primary and this concerns
the cross-check; H2c is unmeasured because the detector's weights are gone (D037). The duty
cycle these labels produce is unaffected — it does not depend on frequency at all.

**Reverses if:** the search band is re-specified in a later pre-registration and the comparison
re-run on data not used to choose it.

## D040 — The pilot labels were scored on the wrong feature distribution, and are withdrawn

**Found by the fresh-context review of W4, not by the author.** The manipulation head was
fitted on `../vernier`'s cached DINOv2 features and applied to features this project extracted
differently, in two independent ways. `scripts/labellers/probe.py`'s own docstring claimed the
pipeline was "vernier's, reproduced rather than re-derived". It was not.

**Defect 1 — pooling.** Vernier pools **every** token (`last_hidden_state.mean(dim=1)`,
`../vernier/scripts/distill_rung1.py`). This project pooled patch tokens only, discarding CLS.
The origin is instructive: vernier's *docstring* says "mean-pooled patch tokens" and its *code*
does not, and this project reproduced the docstring. **Measured impact: none.** Across 60
frames not one prediction changed, and the duty cycle moved by 0.000 — CLS is one token of 257,
so the perturbation is far smaller than the head's margin.

**Defect 2 — colour.** Vernier's frames are colour JPEGs; `ffmpeg_extract_argv` sets no pixel
format. This project decoded `-pix_fmt gray` and replicated the single channel three times, a
choice `src/cyclegraph/corpus/decode.py` justified on the grounds that "every consumer of these
frames is luminance only" — true when written, false once the labeller became a consumer.
**Measured impact, and it decides the matter:**

| | |
|---|---|
| Predictions changed | **6 of 120 (5.0%)** |
| Duty-cycle shift | **0.033** |
| Feature cosine, colour vs grey | 0.951 |

**0.033 against H1a's bound of 0.05.** A preprocessing choice nobody had measured was consuming
two-thirds of the tolerance of the hypothesis it feeds, in a fixed direction. H1a is the test
that selects Arm A or Arm B for the whole main draw.

**The fix is verified, not assumed.** With both defects corrected, features extracted here
reproduce vernier's stored vectors at **cosine 1.000000, max absolute difference 1e-5**, on
three frames drawn from three different source datasets. That is the strongest available check
and it also proves the previous pipeline could not have matched.

**Consequence.** The 462,437 labels in `results/pilot/labels.jsonl` and every derived artifact
— `duty_cycle.jsonl`, `frequency.jsonl` — are **withdrawn** and re-scored. `docs/DECISIONS.md`
D039's H2 verdict rests on those labels and is **provisional** until it is recomputed; the
factor-60 disagreement is far larger than a 0.033 duty-cycle shift could explain, so the
verdict is unlikely to move, but "unlikely to move" is not "re-checked".

**What this says about the process.** Three defences failed silently and one worked. The
contract, the tests and the gates all passed: nothing they check was violated, because a
feature distribution is not a schema. `zip(strict=True)` caught a timestamp misalignment
earlier in the same file, and nothing analogous exists for "these features are not the ones the
model was fitted to". The fresh-context review caught it. That is the argument for the review
step, made concrete.

**Reverses if:** nothing. This is a defect record.

## D041 — The pre-registration gate did not check what it claimed; three exploits, now closed

**Found by the fresh-context review of the amendments.** `scripts/validate.py`'s docstring and
`docs/PRE-REGISTRATION.md`'s own banner both claimed that no sentence of the frozen body could
change without an amendment block quoting it. The reviewer defeated that claim three ways, each
run against the real gate with the hash recomputed, each returning exit 0.

| Exploit | Why it worked |
|---|---|
| Rewrite "Bootstrap B = 10,000." to `B = 200` | 21 characters; the gate skipped sentences under 25 |
| Delete "Nothing else." | 13 characters — and it is the closure that stops any reporting unit below the D019 floor |
| Insert a new sentence into the frozen Clustering paragraph | **additions were never checked at all** |

The third is the serious one. The gate tested only that prior sentences *survived*, so an
insertion passed by construction: nothing was removed, so nothing was missed. The frozen body
is a closed set, and adding to it changes what was pre-registered exactly as much as deleting
from it. A hypothesis could have been added, or a bound loosened by appending an exception, and
every gate would have gone green.

**Three fixes.** The sentence floor is 10 rather than 25, chosen because real pre-registered
sentences are short — the two exploited above are 21 and 13 characters. The version banner is
skipped by *line* rather than by paragraph: the `**Amended:**` paragraph runs on into
substantive prose about the amendment discipline, and skipping the whole paragraph left that
prose unchecked. And the chain check now runs in both directions.

**Turning it on immediately found a real historical violation.** v1.2.0 changed the banner
sentence "The amendment block at the end quotes every prior sentence it replaced" into the
plural and added a clause, without quoting it — in exactly the region the paragraph-skip had
hidden. The quote is added to the v1.2.0 block now, marked with the date and this entry.
D020 did the same thing at v1.1.0 when it strengthened the gate; that this keeps happening is
the argument for strengthening it rather than against.

**The additions rule starts at v1.5.0, and the history behind it is pinned, not excused.**
Versions 1.1.0 through 1.4.0 were written under the weaker rule and their blocks paraphrase new
text in `Now:` rather than quoting it, so they cannot satisfy the check — there are **45** such
additions, 38 of them in v1.1.0. Rewriting those blocks to carry all 45 verbatim would roughly
double the amendments section and would misrepresent what they said at the time. So they are
exempt, and the exemption is **bounded by a pinned count**: if the number of unquoted additions
in that history changes in either direction, the gate fails. The history is frozen rather than
merely forgiven, and every amendment from v1.5.0 on must carry its own additions.

**What this says about the gates generally.** This is the second defect this week found in a
check that was passing (`make typecheck` was the first, D030). Both were invisible for the same
reason: a green gate is evidence only about what it tests, and neither the author nor the gate
can tell you what it does not test. That is the whole argument for an independent context, and
it is the second time it has paid for itself.

**Reverses if:** nothing. This is a defect record.

## D042 — The transition count's denominator was wall-clock; its numerator is fragmented by nulls

2026-09-06.

The H2 review's first finding: unreadable frames do not only sit *between* exertions, they sit
*inside* them, and `docs/RUBRIC.md`'s boundary rule ends a run at every one. A bout interrupted
by a null is counted twice. On the withdrawn pilot labels the reviewer put the inflation at
**2.4–3.7x**, which makes D039's "roughly a sixtieth" closer to a twenty-fifth.

Reading the module against that finding turned up a second thing the reviewer did not name: the
**denominator**. `exertion_segments` finds exertions only where frames were scored, and
`transition_frequency` divided that count by `clip.duration_s` -- the whole clip, unreadable
stretches included. A restricted numerator over an unrestricted denominator imputes *no
exertion* to every span nobody scored. `docs/RUBRIC.md` already fixes duty cycle's denominator
as scored frames and is silent on this one, so the two halves of the same pipeline were using
two conventions on the same series.

**The denominator is changed to scored time. The fragmentation is not repaired.** They are
different kinds of problem and get different answers:

- The denominator is an implementation choice the pre-registration never constrained, and one
  convention is already blessed for the neighbouring quantity. Changing it is consistency, and
  it moves H2a's disagreement **in the unflattering direction** -- scored time is shorter than
  the clip, so transition-counting gets *faster* and the gap to the spectral estimate *widens*.
  A change that makes a failed hypothesis fail harder is not one this project needs to be
  suspicious of, but the direction is stated so nobody has to take that on trust.
- The fragmentation cannot be repaired without joining two bouts across an interval nobody
  scored, which is the gap-filling `docs/RUBRIC.md` forbids and which would move the count in
  the flattering direction. So it is **counted instead**: `null_bounded_segments` reports how
  many segments have an unreadable frame against a boundary, and that number is published
  beside the segment count in `docs/BENCHMARK.md`. A reader can then see how much of the count
  is the work and how much is where the labels ran out. It is never subtracted.

**What this does to D039.** D039's H2 verdict was already provisional under D040, because the
labels it rests on are withdrawn. This entry adds a second reason to re-derive rather than
re-quote it: the *magnitude* it reports is confounded by fragmentation the entry did not
measure, and the recomputation must carry the null-bounded count beside it. The FAILED verdict
itself is not disturbed here -- both effects identified so far move the disagreement the same
way or leave it far outside H2a's 20% bound -- but "not disturbed" is a prediction until the
re-scored labels are in, and it is recorded as one.

Neither change is a pre-registration amendment. H2a bounds the relative difference between two
estimators; it does not define either estimator's denominator, and `docs/RUBRIC.md`'s boundary
rule is untouched.

**Reverses if:** a later pre-registration re-specifies the transition estimator's support, in
which case the denominator follows that specification instead of duty cycle's.

## D043 — The colour re-run held whole clips in memory, and its resume trusted a row's existence

2026-09-06.

D040's fix moved the labeller from grey to colour frames. Nothing else changed, and the run
fell over: two of four workers were OOM-killed, the survivors dropped to 4.8 frames/s against
the ~44 the grey path managed on one stream, and the GPU sat at **0%** while `kswapd` burned a
core. The cause is arithmetic that the change made load-bearing without anyone noticing it was
there: `run_labeller.py` materialised a clip's frames with `list(...)`, and a 1200 s clip at
4 Hz and 960x540 is 4,799 frames -- 2.5 GB in grey, **7.5 GB in colour**. Four workers of that
do not fit in 30 GB, so the box went to swap and stopped being a GPU machine at all.

Three things follow, and the third is the one that matters.

1. **Frames are streamed in batches**, never accumulated. The decoder was already a generator;
   only the consumer was wrong. The decode is capped at the sample plan's length with ffmpeg's
   own `-frames:v` rather than by breaking out of the generator, because closing the pipe early
   makes ffmpeg exit non-zero and the reader raises on it.
2. **ffmpeg's decoder thread pool is capped.** Uncapped it sizes itself to the host and two
   concurrent colour decodes took 6.6 of 8 vCPUs between them, starving the Python side that
   consumes their output. Capping changes no pixel; H.264 slice threading is deterministic.
3. **Resume no longer treats a clip as finished because rows exist for it.** It compares the
   row count against the clip's sample plan, and rewrites the file without any clip that falls
   short before appending. The old set-of-seen-`clip_id`s would have resumed *past* the clip a
   worker was killed in the middle of, leaving a hole that nothing downstream could see -- a
   clip with a plausible duty cycle computed over the fraction of it that happened to be
   written before the kill. Two workers were killed mid-clip, so this is not hypothetical.

The third is the reason this is a decision and not a commit message. The first two are a
performance bug; the third is a **silent data defect that the performance bug exposed**, of
exactly the shape `docs/ARCHITECTURE.md` calls a seam that does not fail loudly. A resume that
cannot distinguish "finished" from "interrupted" produces short clips indistinguishable from
real ones, and the pilot's own gates -- which check that labels exist for every clip -- would
have passed on them.

**Reverses if:** nothing. This is a defect record.

## D044 — Above ~100 mm/s the flow estimator reports the background's motion inside the hand box

2026-09-06.

Fixing a defect in `scripts/bench_flow.py` turned this up. Its `_rotation_residual_px` took an
estimator and **never called it**: it computed the A14 residual from `analytic_flow` alone, so
both arms of D024's comparison would have reported the identical geometry number and the column
meant to separate them could not. The module offered no way to do better -- `signal/synthetic.py`
produced an exact flow field and no frames -- so `render_pair` was added, and with it the
ability to ask what an estimator actually recovers.

**The measurement.** `scripts/measure_flow_gain.py` sweeps hand displacement and reports
*gain*: median recovered flow magnitude inside the hand box over the median true magnitude
there. Published in `results/flow_displacement_gain.json`, seeded and closed-form; no corpus
access. At the pipeline's 480x270 flow resolution:

| Hand speed | Displacement over the pair | Gain |
|---|---|---|
| 20 mm/s | 2.8 px | 0.94 |
| 80 mm/s | 11.4 px | 0.77 |
| 120 mm/s | 17.1 px | 0.22 |
| 320 mm/s | 45.0 px | 0.19 |
| 570 mm/s | 81.5 px | 0.18 |

**The plateau is not noise, and it identifies the mechanism.** It sits at 0.18, which is
`hand_distance_m / background_distance_m` = 0.45 / 2.5 = 0.18. Once the hand's displacement
exceeds what the estimator's pyramid can search, Farneback stops tracking the hand and smooths
the surrounding field across the depth discontinuity -- so inside the hand box it reports **the
background's** motion. `docs/RUBRIC.md` then subtracts the median flow over the mask complement,
which is that same background motion, and the residual the hand speed is read from collapses
toward zero. The estimator and the rubric fail in the same direction, and the second failure
hides the first.

**Why this is worse than a wrong number.** `docs/RED-TEAM.md` A15 and `docs/DECISIONS.md` D023
make a flow failure a null with a reason and never a zero. This is not a failure by that
definition: the field is finite, non-zero, spatially smooth and entirely plausible. `n_flow_null`
does not move, H2c's 10% ceiling is untouched, and no contract validator can see it. It is the
same shape as D039 (a tall peak in the wrong band clears resolvability) and D040 (a probe scored
on features it was not fitted on) -- **a gate that passes quietly**. Three now, from three
different directions.

**Scale.** The speed path is primary under D014, and hand speeds the HAL equations are fitted
over run **255.3-1288.0 mm/s** (Akkas 2015 Table 1, as `exposure/hal.py` records it).
Every speed above about 120 mm/s sits on the plateau. Doubling the decode to 960x540
moves the knee by nothing in mm/s -- the knee is a fixed *pixel* displacement and finer pixels
buy proportionally more of them, so the two curves agree.

**What is not concluded here.** Not that the estimator is wrong for this job, and not that the
pre-registration must change. The pair interval is the independent variable and it is
pre-registered: `docs/RUBRIC.md` and `docs/PRE-REGISTRATION.md` both say the sample is taken
"from the frame pair (t, t + 1/fps)", and `src/cyclegraph/corpus/sampling.py` reads `fps` there
as the 4 Hz analysis rate, giving a **0.25 s** baseline. The corpus also ships a per-clip `fps`,
under which the same sentence would mean consecutive video frames and a ~0.033 s baseline --
about 11 px at 570 mm/s, comfortably inside the tracked region. Which reading was meant is a
question about the pre-registration's own words, and RAFT-small, whose whole design claim is
large-displacement matching, is the other half of D024 and is still unmeasured. **Both are open
and are not being settled by the author's preference after seeing this curve.** The options and
their costs go to the record and to the project's owner, not into a quiet edit.

**Resolved, same day, on the GPU already running: RAFT-small does not rescue it.**
`results/flow_gain_raft.json`, measured with `--estimator raft` on an A10G, the identical
synthetics and seed. RAFT is the better estimator over the middle of the range -- at 960x540 it
holds gain 0.97 out to 34 px where Farneback has already broken -- and it is *worse* at the
smallest displacements, where a 2.8 px field returns gain 0.30. But above the knee the two are
indistinguishable:

| Estimator | Gain at 320 mm/s | Gain at 570 mm/s | Plateau (mean of last three) |
|---|---|---|---|
| farneback-cv2 | 0.19 | 0.18 | 0.176 (480x270) |
| raft-small | 0.17 | 0.18 | 0.180 (960x540) |

Both land on `hand_distance / background_distance`. **So the collapse is not a property of
Farneback and no estimator choice fixes it** -- an estimator that cannot separate the hand
plane from the background at that displacement reports the background, and the rubric then
subtracts the background. D024's A14 column now separates the two arms, but it separates them
over a range the pilot's hand speeds do not sit in.

**What does move it is the baseline.** At 570 mm/s over a ~0.033 s pair -- the reading of
"(t, t + 1/fps)" in which `fps` is the clip's own frame rate, which the corpus ships per clip --
the displacement is about 21 px at 960x540, where Farneback measures 0.99 and RAFT 0.99. The
question D044 declined to settle is therefore the only one left, and it is a question about
what the pre-registration's sentence means, not about tooling.

**Reverses if:** the pair interval is re-specified, in which case the curve is re-measured at
the new baseline; or a hand-only mask (rather than a box) is used for the residual, which would
change what "smoothing across the discontinuity" costs and is not tested here.

## D045 — The speed path's frame pair is the clip's own frame rate, not the analysis rate

2026-09-06. Pre-registration **v1.4.0 → v1.5.0**.

`docs/PRE-REGISTRATION.md` and `docs/RUBRIC.md` both say the speed sample is taken "from a
frame pair (t, t + 1/fps)". `fps` was never defined in that sentence, and
`src/cyclegraph/corpus/sampling.py` read it as the 4 Hz analysis rate, making the two frames a
speed sample is computed from **0.25 s apart**. The release ships a per-clip `fps` under which
the same sentence means consecutive video frames, about 0.033 s apart. Both readings are
available in the words; only one of them works.

**Prior:** "The hand-speed path samples instantaneous speed from a frame pair (t, t + 1/fps) at
each of the same 4 Hz instants".
**Now:** the same, with `fps` named as the clip's own frame rate and explicitly not the
analysis rate.

**Why, measured rather than argued.** D044 swept hand displacement against what a dense
estimator recovers, on rendered synthetics under the corpus lens. At a 0.25 s baseline, hand
speeds across the fitted range 255.3-1288.0 mm/s move the hand 29-167 px, past what either
estimator can match above the low end; both
Farneback and RAFT-small then smooth across the depth discontinuity and report **the
background's** motion inside the hand box, at a gain of 0.18 — which is exactly
`hand_distance / background_distance`. The rubric then subtracts the background's motion, so
the residual the speed is read from collapses. At the clip's own frame rate the same 570 mm/s
is about 21 px, where Farneback measures 0.99 and RAFT 0.99. The defect is the baseline, and
no estimator choice reaches it: `results/flow_gain_raft.json` is the arm that establishes that.

**Why this is not post-hoc, stated plainly because the distinction is the whole point.** No
pilot speed number exists and none can: 100DOH's weights are unobtainable (D037), so no
`HandSpeedEstimate` has ever carried a measurement — every one written so far is
`status: "no_detector"`. H2c is unmeasured, the corpus median speed is unmeasured, and A14's
floor has never been compared against anything. The quantity this sentence governs is
**unobserved**, which is the same position D021 and D034 amended from and the opposite of
D039's, where the result was in hand and the method was therefore left alone. The evidence
that forced this is a synthetic sweep of a known geometry, not a pilot statistic.

**What it costs.** Decode currently resamples to 4 Hz with ffmpeg's `fps` filter, which cannot
produce two adjacent native frames; the speed path needs a seek to `t` and two consecutive
frames at the clip's own rate. That roughly doubles frames *decoded* while leaving frames
*written* unchanged, and `docs/METHOD.md` E2's decode figures must be re-measured at the new
shape rather than carried over. The manipulation series is untouched: it is sampled at 4 Hz and
this sentence governs only the speed path's second frame.

**Reverses if:** a later reading establishes that the corpus's per-clip `fps` is unreliable for
the pairs actually decoded, in which case the baseline is set explicitly in seconds rather than
by reference to a shipped field.

## D046 — D039's H2 verdict is confirmed on the rescored labels, and D040's withdrawal is discharged

2026-09-06.

D040 withdrew the pilot labels and every artifact derived from them, and marked D039's H2
verdict **provisional** until it was recomputed: *"'unlikely to move' is not 're-checked'."*
It has now been re-checked.

**What was re-run.** All 97 pilot clips were re-labelled from scratch with the corrected
feature pipeline — colour frames, all tokens pooled — on the same probe and the same inherited
hand-count head. `scripts/verify_labels.py` reports every clip carrying exactly the rows its
sample plan calls for, from one corpus revision. Duty cycle and the frequency axis were then
recomputed from those labels alone; nothing was carried over.

**The verdicts do not move.** H2a FAILED and H2b passed, as in D039, and the mechanism is the
same one: the great majority of resolved spectral peaks still sit below 0.05 Hz, slower than
the slowest cycle `docs/RUBRIC.md`'s own 60 s floor contemplates. D040 predicted this — a
0.033 duty-cycle shift cannot explain a two-order-of-magnitude disagreement — and recorded the
prediction rather than acting on it. The prediction held, which is worth exactly as much as it
is worth: it is now a measurement instead of an expectation.

**Three things changed underneath the verdict and none of them rescued it.** The transition
estimator's denominator became scored time (D042), which widens the disagreement rather than
narrowing it. The bout count's null-boundary confound is now measured and published beside it
(D042) rather than sitting unquantified inside H2a. And three clips that the first run wrote
short — 12%, 32% and 66% of their frames missing, from HTTPS reads that ended mid-stream while
ffmpeg still exited 0 — were caught by the new completeness check, dropped and re-decoded
(D043). The first run's aggregate shortfall was 1.1385% of planned samples, above
`docs/METHOD.md` E2's 1% ceiling; the completed run is at zero and the labeller now gates on it.

**What is still not measured.** The speed path. `make hal`'s speed gate FAILs because no
`HandSpeedEstimate` carries a measurement — 100DOH's weights are unobtainable (D037) and every
such record is `status: "no_detector"`. H2c is unmeasured, and D045 changed the pair the speed
path is computed from, so the speed axis is not merely unmeasured but unmeasured *at a
definition nothing has ever been run against*.

**Reverses if:** the labels are withdrawn again, on the same standard D040 set.

## D047 — EgoHOS replaces 100DOH, and a mask's hand box is its axis-aligned bounding box

2026-09-06. Rubric **v1.3.0 → v1.4.0**. No pre-registration amendment: it says "detector hand
boxes" and "the clip's median box width" and defines neither's source, so a box derived from a
mask satisfies it as written.

**Why now, and not under the trigger `docs/METHOD.md` anticipated.** METHOD names EgoHOS as
the fallback "if 100DOH's coverage fails H2c". That trigger has not fired and cannot: coverage
has never been measured, because 100DOH's weights are unobtainable (D037, re-probed 2026-09-06
against a live EgoHOS control). Switching is therefore a different decision from the one METHOD
anticipated, taken for a different reason — the primary detector cannot be downloaded, by
anyone, which breaks `docs/REPRODUCTION.md`'s promise independently of what this project does
next.

**The definition.** `hand_box_width_px` from a segmentation mask is the width of the
**axis-aligned bounding box of the mask's hand pixels**, per hand, and `docs/RUBRIC.md`'s
"largest detected hand box" then selects among those by area, unchanged. EgoHOS segments left
hand, right hand and interacting objects; only the two hand classes are read, and an object
touching a hand is not part of it.

**Why the axis-aligned box, argued rather than assumed.** Three candidates: the mask's
bounding box, the short side of its minimum-area rectangle, and the square root of its area.
The last two are better proxies for *hand breadth* in isolation, which is what the 85 mm
constant is. They are rejected anyway, because the rubric's rule is not "estimate hand breadth"
— it is "take the median detected box width and let it stand in for hand breadth". A bounding
box keeps the same functional form as the detector box it replaces, so the substitution changes
where the box comes from and not what quantity is being taken. Swapping in a different
estimator of a different quantity would change two things at once and make the change
unauditable.

**What it costs, stated because it is not zero and cannot be measured.** A human-annotated
detector box and a mask's tight bounding box do not agree: annotation conventions include
margin that a mask does not. The offset is systematic, and it enters mm/s **linearly** through
`hand_breadth_mm / median_box_width_px`. It cannot be bounded by running both on the same
frames, because 100DOH cannot be run at all.

**But it is not unquantified.** A box-convention offset of *x*% is arithmetically identical to
an *x*% change in `hand_breadth_mm`: both scale mm/px and nothing else. `docs/BENCHMARK.md`'s
sensitivity table already re-runs HAL at 79.5 and 90.4 mm against 85, which is −6.5% and
+6.4%, so the table's existing rows *are* the sensitivity to a box-convention offset of that
size, and a reader can read them as such. What is not covered is an offset materially larger
than 6%, and whether the real one is larger is unknown. `docs/COVERAGE.md` carries it as a gap,
not as a resolved question.

**Reverses if:** 100DOH's weights become obtainable, in which case both detectors run on the
same frames, the offset is measured rather than reasoned about, and the primary detector
returns to the one `docs/METHOD.md` pre-registered.

## D048 — A mask's hand box bounds its largest connected component, not every pixel of the class

2026-09-06. Rubric **v1.4.0 → v1.5.0**. This corrects D047, one day old, before any detection
was written.

D047 defined the box as "the axis-aligned bounding box of the mask's hand pixels". On real
frames that is wrong, and the smoke run said so. Measured over 120 pilot frames at 960x540,
where a hand at the assumed 0.45 m subtends about **96 px**: box widths came out at a median
of 132, a p90 of **484** and a maximum of **676** — 70% of the frame width. A segmenter emits
scattered false positives, and a bounding box over a disconnected mask spans the specks rather
than the hand.

**The direction matters more than the size.** `hand_breadth_mm / median_box_width_px` is a
**divisor**: an inflated box makes every pixel worth fewer millimetres, so every speed on the
clip comes out *lower*. The flattering direction, on the primary axis, from a definition this
project wrote itself.

**Now:** the box bounds the **largest connected component** of that hand's mask, and
`MIN_MASK_PIXELS` applies to that component rather than to the class total — otherwise a hand
made only of specks clears the floor by summing them and gets a box the size of the scatter.

**Why the tests did not catch it, which is the part worth keeping.** `boxes_from_labels` was
written as a pure function and tested offline precisely so a scale error could not first appear
on a rented GPU. That was right and it still missed this, because every fixture was a **clean
rectangle**: a synthetic mask has no false positives, so no test could distinguish "bounds the
class" from "bounds the hand". The gap was not too few tests but fixtures drawn from the
author's idea of the input rather than from the input. The smoke run's box-width percentiles
cost nothing and found it in one pass; they are now part of what a smoke run reports.

**Correction to this entry's own justification, 2026-09-06 (review finding 6).** The line
above — "Corrected before any detection was written" — and rubric v1.5.0's repetition of it are
a claim about the *output artifact*, not about the quantity. This project's test is whether the
quantity the amended sentence governs was still unmeasured, and it was not: the evidence for the
change is 120 pilot frames of `median_box_width_px`, and the change was made *because of* those
numbers. D045, two entries earlier, is scrupulous about exactly this distinction — "the evidence
that forced the change is a synthetic sweep of a known geometry, not a pilot statistic" — and
these two amendments were held to different standards one section apart.

The change still stands, on a ground that has to be stated rather than implied: the prior
definition **demonstrably did not measure the quantity it named**. A bounding box over a
disconnected mask is not "the hand's box" under any reading; 70% of the frame width is not a
hand. That is a different justification from "the quantity was unmeasured", and a weaker one —
it relies on the defect being visible without reference to whether the resulting numbers were
convenient. Two things make it checkable rather than a matter of trust: the direction is
**anti-flattering** (the box is a divisor, so the correction raises every speed), and the
finding is reproducible from the published percentiles without seeing any pilot value.

**Reverses if:** a later reading shows the largest component regularly drops a genuinely
detached part of one hand — a gloved finger segmented separately, say — in which case the rule
becomes a size-weighted union rather than a single component, measured rather than assumed.

## D049 — The same memory defect, in the sibling path, because only the path that fell over was fixed

2026-09-06.

D043 recorded that the labeller materialised a clip's frames and that colour made it fatal:
4,799 frames at 960x540 in RGB is 7.4 GB, four workers of that exhausted a 32 GB box, two were
OOM-killed. The fix streamed the decode.

`scripts/run_detector.py` had the identical defect and it was not fixed, because it had not yet
failed. The EgoHOS run was launched, three workers each began decoding a 1200 s clip whole, and
fifteen minutes later the run had written **zero rows** and was at 14 GB and climbing. It was
stopped before it repeated the OOM.

**The generalisation that was available and not taken.** D043 named the cause precisely — a
`list(...)` over a colour decode — and stopped at the file where it was found. Both scripts
decode the same corpus at the same resolution through the same helper; the second was one grep
away. A defect record that names a mechanism has said something about every place the mechanism
lives, and treating it as a fact about one file is how the same bug gets paid for twice.

**Fixed the same way**, plus a test. There is nothing to assert on in the output — the run
produces correct rows right up until the machine swaps — so `tests/test_detector_streaming.py`
pins the *shape*: `stream_clip` is a generator, and the pilot loop calls it rather than
`decode_clip`. That follows `tests/test_feature_fidelity.py`, which pins D040 the same way.
`decode_clip` stays for the smoke path, which is bounded by `--smoke` and small by construction.

**What it cost:** about 20 minutes of a `g5.2xlarge` and one restart. Nothing was corrupted --
the run wrote no rows, so there were no partial clips, and the resume logic had nothing to
clean up.

**Reverses if:** nothing. This is a defect record.

## D050 — Flow decodes at 960x540, a measured optimum, and the speed path still fails above ~900 mm/s

2026-09-06.

D045 moved the speed pair to one frame of the source video. That changes what displacement the
estimator sees, so the decode resolution — which nothing had ever chosen — became a live
parameter. Swept at the amended pair on the rendered synthetics
(`results/flow_gain_by_resolution.json`), gain inside the hand box:

| Decode | 301 mm/s | 602 mm/s | 903 mm/s |
|---|---|---|---|
| 480x270 | 0.96 | **0.77** | 0.22 |
| **960x540** | 1.00 | **0.99** | 0.20 |
| 1440x810 | 1.00 | 0.20 | 0.20 |
| 1920x1080 | 1.00 | 0.20 | 0.19 |

**The knee is not monotone in resolution, which is the part worth understanding.** A dense
estimator's search range is in *pixels*; a higher resolution spends the same physical motion on
more of them, so 1440 and 1920 fail at a speed 960 handles. And 480 is worse than 960 in the
other direction: the hand box is only 48 px there, so the depth discontinuity sits inside the
window and is smoothed across. 960x540 is a **measured optimum, not a maximum**, and the
pipeline moves to it from the 480x270 nothing had justified.

**Tuning the estimator does not extend it.** Raising the pyramid to 5 and 6 levels and the
window to 21 and 31 px, at 960x540: gain at 602 mm/s went 0.993, 0.993, 0.988, 0.241, 0.262.
Bigger windows are *worse*, which identifies the mechanism as the smoothness prior rather than
the search range — a wider window straddles the hand/background boundary and averages across
it. That is intrinsic to dense flow with a global smoothness assumption, and it is why neither
RAFT (D044) nor parameters reach it.

**What this leaves, stated rather than buried.** The speed path is faithful to about
**600-700 mm/s** and collapses above **~900 mm/s**, and the HAL equations are fitted over
**255.3-1288.0 mm/s** (Akkas 2015 Table 1). So the top of the band is not measured, it is
*under*-measured, in the flattering
direction, by a factor approaching five. This is not fixed here and is not fixable with a dense
estimator; it is a bound on what the speed path can say, and `docs/COVERAGE.md` carries it.

**Chosen before any pilot speed exists**, on synthetics whose ground truth is exact geometry.
No hypothesis is decided by it and no pilot number has ever been produced on this path.

**Reverses if:** a sparse or hand-masked estimator is measured on the same synthetics and holds
gain above 900 mm/s, in which case the resolution sweep is re-run for it and this optimum is
that estimator's, not the pipeline's.

## D051 — The exactly-zero flow rule does not fire on the case it was written for

2026-09-06.

`docs/RED-TEAM.md` A15 requires a flow failure to be a null with a reason and never a zero, and
D023 implements that at the sample level: an exactly-zero residual inside the box is the A15
signature, so it becomes a null. `== 0.0` exactly, deliberately — D023 argued that nulling
*small* residuals would bias the corpus upward, which is right.

**Measured, it does not fire.** Running the stage over pairs built from one frame twice — the
degenerate case D023 names — the record comes back `status: "ok"`, `n_flow_null: 0`, and
`rms_speed_mm_s: 3.5e-07`. Farneback on two identical frames returns a **tiny non-zero** field,
not a zero one, so neither the estimator's own `field.any()` guard nor D023's exact-zero rule
sees it. The sample is counted as a real measurement of almost no motion.

**The direction is the usual one.** A clip of such samples reports a speed near zero, which
maps to a low HAL. Flattering.

**The rule is not loosened.** A threshold would null real slow motion and bias upward, which is
exactly what D023 refused and still refuses. What is added instead is an **exact** check that
costs nothing and needs no threshold: if the two frames of a pair are byte-identical, that is
the same frame twice — a decode fact, not a measurement — and the sample is a null with that
reason. Real sensor noise means genuinely still footage never produces byte-identical frames;
duplicated frames from a decoder do.

**What this corrects in D023.** That entry says the exact-zero rule catches "identical or
degenerate frames". It catches neither, in floating point. The `flow_null_rate` is therefore an
even weaker lower bound on flow failure than D023 already warned it was, and the entry's
statement of what it does catch was wrong rather than merely incomplete.

**How it was found.** A mutation test. An integration test asserting `rms_speed_mm_s > 0`
passed when the pair was built from one frame twice, because 3.5e-07 is greater than zero. The
assertion was replaced with one that checks the value is the *right size* against a known hand
motion, and the mutation then failed as it should. An assertion that only checks a sign will
accept any bug that leaves the sign alone.

**Reverses if:** nothing. This is a defect record.

## D052 — Fresh-context review: a dead gate, and a debounce that stopped early on nulls

2026-09-06. `docs/WAVES.md` requires a review from a context that did not produce the work. This
one was given the session's diff, `CONTRACTS.md`, the seam list and the checklist, and
explicitly not the author's account. It returned fourteen findings. The two that change numbers
are here; the rest are tracked below and in the entries that follow.

**1. `debounce` stopped at the first short run it could not absorb.** A run flanked by nulls on
both sides has nothing to absorb it into, and the loop returned instead of moving on — so every
later flicker in the clip stayed. Reproduced directly: a single-frame gap between two 20-frame
bouts is absorbed on a series without nulls and left in place on one with them.

The consequence is the one this project cares about most: **the segment count became a function
of where the unreadable frames fell**, which is the confound D042 introduced `null_bounded_segments`
to keep *out* of the count. Re-run on the pilot's rescored labels, total exertion segments went
**18,075 → 12,042**, a third fewer. Every count D042 and D046 rest on was inflated by half.

**The H2 verdicts do not move.** H2a still FAILS, H2b still passes, and 75 of 93 resolved peaks
still sit below 0.05 Hz. Transition-counting got *smaller*, which narrows its disagreement with
the spectral path, and it is still far outside H2a's 20% bound. D046 stands; the magnitude it
was derived from was wrong, and is corrected here rather than left to be discovered.

**2. `build_signal`'s H2c gates summed a list nothing appended to.** `estimates` was declared
and read three times and never written. So coverage was always 0.0 and always FAILED, the
flow-null gate was never evaluable and always FAILED, and the conflict gate divided by zero
samples and **always PASSED**.

The comment directly above it reads: *"Not `>= 0`, which is what this checked and which no run
could ever fail. A gate that cannot fail is not a gate."* The replacement was unfalsifiable for
a different reason, three lines under a note about unfalsifiable gates.

**Worse, the failure was visible and misread.** The integration test's own output printed
`FAIL H2c: hand-box coverage` on a fixture where every instant carried a box, and it was read as
"correct, no detector has run". A permanent FAIL is as uninformative as a permanent PASS, and
this project has now made that mistake twice in one session — the other was reading a `make
validate` failure as success because the absent line was the signal.

**Both are now pinned by tests that fail on the defect**, and the integration test asserts the
gates can *pass* on a fixture where they should, which no test did before.

**Reverses if:** nothing. This is a defect record.

## D053 — H4 was confirmed by a corpus that carried no evidence about it

2026-09-06. Review finding 4.

H4 asks whether exposure is set by the site or by the individual, and compares between-factory
variance against between-worker-within-factory variance. The second is computed only over
factories that contributed **two or more workers**. Where none did, the list is empty, its mean
defaults to `0.0`, `ratio` short-circuits to infinity, and `holds` — defined as `ratio > 1` —
returned **True**.

Reproduced: three factories, one worker each, every HAL identical. Nothing varies anywhere.
`between_factory` 0.0, `within` 0.0, ratio infinity, **HOLDS**. `scripts/score_hal.py` printed
`H4 variance ratio: HOLDS` from it.

**This is D034's defect, one hypothesis over.** That entry corrected H2b because "H2b was
satisfiable by a corpus with no repetition in it" — a hypothesis confirmable by data that cannot
bear on it. The same shape sat in H4 and the correction was not carried across, exactly as D049
failed to carry D043's resume fix to the sibling script. Both times the general form of the
finding was available in the entry that recorded it, and both times only the instance was fixed.

**Now:** `VarianceComponents.evaluable` requires at least one factory with two workers **and**
non-zero between-factory variance, and `holds` requires `evaluable`. `score_hal` prints
`NOT EVALUABLE` rather than a verdict. An unevaluated hypothesis is neither confirmed nor
falsified, and saying so is not a failure of the pipeline — reporting HOLDS was.

**Reverses if:** nothing. This is a defect record.

## D054 — Two published fields could not say "not measured", so they said zero

2026-09-06. Contracts **v1.4 → v1.5**. Review findings 7 and 8.

`docs/ARCHITECTURE.md`'s seam is that absence is a value with a reason and never zero. Two
schema fields had no way to express absence, so the code supplied a number:

- **`HALScore.duty_cycle`** was non-nullable, and the caller wrote `duty.duty_cycle or 0.0`. A
  clip whose duty cycle could not be computed was published with the same `0.0` as a clip whose
  hands never engaged. The record has two statuses — `no_input` and `zero_duty_cycle` — that
  exist precisely to keep those apart, and the fabricated zero put them back together in the one
  field a reader averages. Now null, and null exactly under `no_input`.

- **`FrequencyEstimate.resolvability_floor`** was required whenever `method == "spectral"`, and
  `cycles/spectral.py` wrote **1.0** for clips it never transformed. 1.0 is below the smallest
  value the formula can produce — **5.30**, at the two-bin minimum — so it was a floor no clip
  could ever have had, on a field `docs/RUBRIC.md` v1.2.0 made load-bearing precisely so a
  reader could check `resolvable` against it.

  The rule is now that the floor accompanies a **judgement**: it is present exactly when
  `peak_power_ratio` is, because a floor without a ratio judged nothing and a ratio without a
  floor cannot be read. A constant series, whose periodogram *was* computed, now records a real
  ratio of 0.0 against a real floor instead of being lumped in with the unmeasured.

- **`HandSpeedEstimate.flow_null_rate`**, added 2026-09-06 for the same reason. It is nulls
  over *boxed* samples, so with nothing boxed the ratio has no value; it carried `0.0`, which
  reads as "the flow never failed" on a clip where flow was never attempted. The review rated
  this one MINOR because the status discloses it and both aggregate gates guard it. It is fixed
  anyway: leaving one instance of a mechanism after fixing two is what D049 and D053 did, and
  the review found both.

**The revision invalidates stored records, and that is the intended behaviour.** Every
`HandSpeedEstimate` on disk was written under v1.4 with `flow_null_rate: 0.0` and no boxes, so
`make hal` now refuses to load them instead of accepting them — the same rule `corpus_rev`
enforces, that records written under two definitions are never pooled. They are the placeholder
`no_detector` records and are regenerated from the real detections.

A reader hitting that refusal sees a pydantic error and not "this file predates the contract",
because records do not carry a `contracts_rev` the way they carry `corpus_rev`. That is a real
gap and it is not fixed here: adding the field would invalidate every stored record a second
time, for a message.

**All three were forced by the schema, which is the part worth keeping.** None was a careless
line: a non-nullable field leaves a caller no way to be honest, so the fix belongs in the
contract and not in a convention about what to write. The seven seams say absence must be
sayable; these are three places where it was not.

**Reverses if:** nothing. This is a defect record.


## D055 — Three entries quoted the wrong fitted range for the Akkas equation

2026-09-06. Review finding 13.

D044 and D050 both say "the HAL equations are fitted over 400-1000 mm/s". They are not.
`src/cyclegraph/exposure/hal.py` carries `AKKAS_2015_RANGE = FittedRange(255.3, 1288.0, 11.0,
100.0)` against a comment citing Akkas 2015 Table 1, and that constant is what `out_of_range`
is computed from — so the code and the prose disagreed, and the code is the one with a source.

**Where the wrong number came from.** D021 tabulated the cost of the A14 floor at 400, 612, 800
and 1000 mm/s — a set of evaluation points chosen to span a plausible working band. Those four
numbers were later quoted as though they were the equation's fitted range. A band someone chose
to tabulate and a range a paper fitted over are different things, and one became the other by
repetition across three entries.

**It matters in the direction that makes the earlier entries too kind.** D050 argued that the
speed path's collapse above ~900 mm/s leaves "the top of the band" unmeasured, with the band
ending at 1000. The real range runs to **1288 mm/s**, so the unmeasured portion is larger than
D050 said, not smaller. The correction is applied in place in D044, D050 and
`docs/COVERAGE.md`.

**Reverses if:** the Table 1 figures in `exposure/hal.py` are themselves wrong, which
`docs/SURVEY.md` S3's golden cells would show, since they are checked against the paper's own
table rows.

## D056 — D022's drop reached one record and not the other, and it inflated H2c

2026-09-06. Found while checking, before the speed path's first real run, that the rule the
original plan called "the highest-cost mistake available in W3" was actually implemented.

D022 makes `hands_visible` label-sourced and `hand_box_width_px` detector-sourced, and requires
that **a detector box on a frame the labeller called `hands_visible: 0` is dropped and counted**.
`signal/frames.py:resolve_conflicts` does exactly that — and it is applied only to the
`FrameSignal`. `scripts/build_signal.py` built the speed samples from the **unresolved** boxes,
so a box discarded from one record was still counted in the other's `n_with_box`, and an RMS
residual was taken inside it.

**What that costs.** `coverage = n_with_box / n_samples` is H2c's pre-registered gate, and the
inflation is in the direction that makes the gate **easier to pass** — on the number that decides
whether the speed path is reported at all, or whether D014's switch to spectral-primary fires.
It also puts a residual inside a box on a frame with no visible hand, which is background motion
scored as hand speed.

**Neither the fresh-context review nor any test caught it.** The review read the diff and the
contracts; this rule is satisfied in the file it looked at, and the omission is in a different
file's *use* of that file. Every test exercised a fixture where the labeller and the detector
agreed, so no test could tell the two paths apart. The fixture that finds it has the detector
seeing a hand at every instant and the labeller denying it in half of them.

**One definition, two call sites.** `box_is_contradicted(label)` is now the rule, used by
`resolve_conflicts` and by the speed path. The raw box width still reaches `FrameSignal` so the
conflict is counted where `docs/BENCHMARK.md` reports it — dropping it earlier would have made
the published "box dropped: labeller reported no visible hand" row read zero.

**Timing.** Caught before the detections were consumed, so nothing has to be withdrawn. Had the
signal pass run first, H2c would have been evaluated on an inflated coverage and the result
published as a pre-registered gate outcome.

**Reverses if:** nothing. This is a defect record.

## D057 — The spectral path carried its own copy of the clip floor

2026-09-06. Found by looking for more of D056's shape rather than waiting to be told.

D056 was a rule defined once and applied at one of its two consumers. That is a class, not an
incident, so the obvious next question is where else a rule has more than one home. The clip
floor is one: `exposure/duty.py` and `signal/frames.py` compare against `models.MIN_CLIP_S`,
and `cycles/spectral.py` compared against a literal `60.0`.

**Nothing is wrong today** — `MIN_CLIP_S` is 60.0, so every path agrees. What was wrong is that
they agreed by coincidence: changing the rubric's floor would have moved two paths and left the
spectral one silently on the old value, and the divergence would show up as a frequency estimate
existing for a clip that duty cycle refused to score. The original plan's acceptance criterion
for the manifest unit said "the module contains no literal 60"; the same criterion was never
applied to `cycles/`.

The test is textual, like `tests/test_signal_ports.py`'s shard-token check, because an import
check passes a module that imports the constant and then ignores it. It flags a `duration_s`
comparison against any non-zero literal and leaves positivity guards alone.

**The same sweep found a second, larger one: the hand breadth had three homes.** 85 mm is the
constant every reported speed is divided by. `signal/speed.py` defines `HAND_BREADTH_MM`,
`scripts/build_signal.py` and `scripts/measure_a14_floor.py` import it — and
`signal/synthetic.py` carried it as a literal default while `scripts/measure_flow_gain.py` kept
a private copy. `docs/BENCHMARK.md`'s sensitivity table re-runs HAL at 79.5 and 90.4 mm against
that constant, so a copy that did not move would have left the synthetic geometry describing a
hand the pipeline no longer assumes — and the A14 floor and the gain curves are both computed
from that geometry. All four now read one definition.

**Reverses if:** nothing. This is a defect record. It is recorded because the way it was found
is the point: D056 was a class, so the next move was to sweep for the class rather than wait
for the next instance to surface.

## D058 — The labels carried no `corpus_rev`, so the check for it passed on nothing

2026-09-06.

`scripts/verify_labels.py` reports "corpus revisions present: 1" and fails if there is more than
one, because `corpus_rev` is on every contract record for one reason: records from two corpus
revisions are never pooled. **The label rows never carried the field.** `row.get("corpus_rev",
"")` returned `""` for all 462,437 of them, the set had one element, and the check passed —
having read nothing.

**This corrects evidence already given.** D046's checkpoint cited "462,437 of 462,437 planned
rows, one corpus revision" as the basis for re-deriving H2's verdict. The row count was real.
The revision claim was not: there was no revision on any row to count. The verdict does not
depend on it — the labels came from a single run against a single pinned revision — but the
statement was of a check that had not happened, which is worse than not making it.

**Found the same way as D057**, by sweeping for a class rather than waiting: a check that cannot
fail is the same defect whether the condition is trivially true (D052's conflict gate), computed
over an empty denominator (D052's null gate, D053's H4), or — here — read from a field that does
not exist. That third form is the hardest to see, because the code looks like it is checking
something.

**Fixed in three parts.** The labeller writes `corpus_rev` on every row. `verify_labels.py` now
distinguishes "one revision" from "no revision recorded" and says which, instead of reporting
the second as the first. And the existing 462,437 rows are stamped with the revision they were
in fact produced at — disclosed here as a retro-stamp rather than a measurement, and safe only
because the run took `--corpus-rev` and read one pinned revision throughout.

**Detection rows still carry no `corpus_rev`**, and are not stamped: they were being written
while this was found, and rewriting a file three workers were appending to is how the partial
clips of D043 happen. `verify_labels.py` now reports that absence plainly instead of counting it
as agreement.

**Reverses if:** nothing. This is a defect record.

## D059 — The flow estimator is Farneback, decided by the rule D024 fixed beforehand

2026-09-06. `results/flow_benchmark.json`, both arms, 200 real pilot pairs from 20 clips,
seed 777, at the pair D045 defines and the resolution D050 chose.

| | pairs/s | flow-null | clears ceiling | A14 residual, px | declared cost |
|---|---|---|---|---|---|
| farneback-cv2 (CPU) | 7.57 | 0.000 | yes | **1.217** | none; cv2 is in the `signal` extra |
| raft-small (A10G) | 21.5 | 0.000 | yes | **1.014** | torch, undeclared |
| *geometry alone* | — | — | — | *1.146* | — |

**Rule 2, the primary one, does not separate them.** Both return a field on every pair.

**Rule 3 decides it: lower total pilot cost.** RAFT is 2.8x faster per pair and needs a GPU to
be so. Farneback needs no GPU and parallelises across processes — measured on this box, eight
workers reach about 20 pairs/s against one worker's 7.6, and cv2 does not thread a single call.
Pricing the pilot's ~388,000 flow calls: RAFT on the `g5.2xlarge` is ~5.0 h at $1.212, about
**$6**; Farneback on a CPU instance of the same generation is ~1.3 h at $1.428, about **$2**.
Rule 5's tiebreaker, written before any rate was seen, points the same way: RAFT costs a
declared torch dependency and Farneback costs nothing.

**The A14 column favours Farneback for a reason that is not speed.** It reports the residual an
estimator leaves on the rotation synthetic, against a geometry-only floor of 1.146 px — the
error the rubric's scalar ego-motion leaves when the field is *exact*. Farneback lands at 1.217,
above the floor: its own error adds to the geometry's, which is what an estimator's error does.
RAFT lands at **1.014, below the floor** — and a residual smaller than exact geometry allows can
only come from under-recovering the field. That is D044's mechanism in miniature and it points
the flattering way: an estimator that makes A14 look smaller than the geometry says it is has
not mitigated A14, it has hidden a little of it.

Had rule 3 gone the other way this column would have been the argument against taking it, which
is why D025's plan put it in the table.

**What this does not claim.** Farneback is not good here — D044 and D050 measure it recovering
0.18 of a working hand's motion above ~900 mm/s, and RAFT is no better there. The choice is
between two estimators that share a ceiling, on cost and on which of them is honest about the
residual below it.

**Reverses if:** the speed path moves to an estimator that does not smooth across the
hand/background boundary, in which case the comparison is re-run rather than inherited — the
rates here are for a 960x540 pair one source frame apart and nothing else.

## D060 — Two uncaught exceptions cost six clips of the pilot, and both had a rule already

2026-09-06. The signal pass wrote **91 of 97 clips**. The six missing were not skipped by any
rule; two workers raised and died, and every clip still queued behind them was never attempted.

**The two exceptions, and why both were right to refuse and wrong to raise.**

- `ego_motion` rejects a hand mask with no complement: *"a full-frame hand mask is a failure,
  not a zero ego-motion."* That is correct — with no background there is no camera motion to
  subtract, and returning zero would report the camera's motion as the hand's. It is D048's
  segmentation leak at its limit, where the box reaches the whole frame.
- `decode_gray_frames` raises `RuntimeError` on ffmpeg's non-zero exit, which is right too: a
  decode that dies mid-stream is not a short clip, it is a failure.

**Both are refusals the rubric already has an answer for**, and it is not `raise`: absence is a
value with a reason. A null sample carries the reason; a stack trace carries it out of the
process and takes the shard's remaining clips with it. All six lost clips are 1200 s — the
longest, so the most pairs and the most chances to meet either condition.

**Fixed at both levels.** `speed_sample` catches the ego-motion refusal and returns a null with
the reason attached, so a full-frame mask costs one sample rather than a run. `build_signal`
wraps the decode loop, so a clip that dies mid-stream keeps what it decoded, has the rest marked
absent-with-reason by the gap loop that already existed, and lets the shard continue. Failed
clips are written to `signal_failures.jsonl` rather than only printed.

**The gates on 91 clips are not the pilot's answer**, and were not read as one. H2c is
pre-registered "on the pilot", and a gate computed over 94% of it is the partial-denominator
mistake D052 corrected in a different file. The six were re-run before any verdict was recorded.

**Reverses if:** nothing. This is a defect record.

## D061 — W3's exit condition is met: H2c passes on the pilot, and the aggregate is suppressed

2026-09-06. `docs/WAVES.md`'s W3 gate, verbatim: *"Pilot factory manifest reconciles against
published counts; decode failure rate <1%; `FrameSignal` and `HandSpeedEstimate` written for the
pilot; A14 synthetics pass"*. All four hold. The verdicts are the publishable part; the values
stay in `results/pilot/` (D018).

**H2c PASSES, both halves.** Detector hand-box coverage clears the pre-registered 60% floor and
the flow-null rate is within the 10% ceiling, computed over all 97 clips from one file rather
than per shard (D052). Every clip with a speed record produced a HAL, and at least one clip
scored on the speed path — the first exposure values this project has computed from a
measurement rather than a placeholder. All 194 records validate against contracts v1.5, and
carry the provenance the decisions require: `mask_source: egohos` (D047) and
`flow_method: farneback-cv2` (D059).

**The corpus aggregate is SUPPRESSED, and that is the correct outcome, not a failure.** D019's
k-anonymity floor needs 5 factories and 50 workers; the pilot is one factory by D012. So **H3,
H4 and H5 are not answerable here at all** — not "failed", not "untested pending data", but
structurally outside what a single-site pilot may publish. The stratum prints as suppressed
rather than being omitted, which is the rule.

**What the pass does and does not license.** It says the detector finds hands often enough, and
the flow estimator returns a field often enough, for the speed path to be computed on this
factory. It says nothing about whether the speed is *right*: D050 measures the path collapsing
above ~900 mm/s against an equation fitted to 1288 mm/s, D047 records that the box-convention
offset against the pre-registered detector can never be measured, and `docs/COVERAGE.md` still
names the absent ergonomist as the largest gap. A gate that tests coverage has tested coverage.

**Six clips had to be re-run** after D060's uncaught exceptions, and the per-clip flush added in
the same hour is why they survived the instance's shutdown timer firing mid-re-run. The gates
were not computed until all 97 were present.

**Reverses if:** the labels are withdrawn again, on the standard D040 set, or the detector is
replaced — both would require the coverage number to be re-measured rather than inherited.

## D062 — Measured hypotheses were reporting as UNTESTED, because the gates printed and saved nothing

2026-09-07.

`MEASUREMENT_CARD.json` reads one verdict file per claim from `results/` and treats a missing
file as `UNTESTED` — which `card/build.py` defends as the truth: *"nothing has produced that
number"*. It was not the truth. H2a and H2b were measured on 2026-09-06 and re-derived after
D052; H2c passed on the full pilot the same day. All three read `UNTESTED` on the card, because
the scripts that evaluate them **print a PASS/FAIL line and persist nothing the card can read**.

So W8's artifact — the one thing in this project a reader is meant to consult — disagreed with
the project's own results, in the direction of understating what had been done. The card was
right about its rule and wrong about the world, and nothing connected the two.

**Fixed by writing the verdicts where the card looks.** `estimate_frequency.py` writes `h2a` and
`h2b`, `score_hal.py` writes `h2c`, `compare_rates.py` writes `h1b`. Each carries a status from
the closed set `card/build.py` already validates against, so an unknown string is refused rather
than silently treated as untested.

**H1 and H2 are conjunctions and are rolled up explicitly** by `scripts/roll_up_claims.py`,
not inferred by the card. The card generates and must compute no verdict of its own, or the
artifact would depend on logic no measurement produced. A parent whose parts are not all present
is **UNTESTED and never HOLDS**: a conjunction over an incomplete set is unevaluated, not
satisfied — the rule D052 and D053 arrived at for gates over absent data, applied to claims.

**The card now reads:** H2 FAILED, from H2a FAILED with H2b and H2c holding; H1 UNTESTED while
H1b is still running and H1a is unfunded; everything else UNTESTED. Verdict `NOT_VERIFIED`, exit
nonzero, which is the stage working.

**Reverses if:** nothing. This is a defect record.

## D063 — A stalled decode had no deadline anywhere, and looked exactly like slow work

2026-09-07.

The 8 Hz labelling run for H1b stopped at 50 of 97 clips and **sat for eleven hours**. The
Python process was at 0.0% CPU with an ffmpeg child holding an open HuggingFace CDN read. No
error, no exit, no log line. Nothing distinguished it from a long clip.

**There was no read deadline in the pipeline at all.** `decode_gray_frames` blocks in
`process.stdout.read(frame_bytes)`, and the `timeout_s` it carries applies to
`process.communicate()` in the `finally` block — reached only *after* stdout is exhausted, which
a hung ffmpeg never does. The guard that existed protected the path that could not hang.

**The expiring signed URL is a red herring**, and worth writing down so the next reader does not
chase it: the CDN URL expired at 06:37 UTC and the stall began around 01:37, five hours earlier.
The URL expiry is a consequence of the hang, not its cause.

**Fixed with ffmpeg's own `-rw_timeout`, on the input**, so a stalled read aborts and ffmpeg
exits non-zero — which `decode_gray_frames` already turns into a `RuntimeError` and which
D060's per-clip wrapper already catches. The fix is one argument because the machinery to
handle a failed decode was built the day before; what was missing was any way for the failure
to *occur*.

**This is the fourth shape of the same defect this project has produced**: a check that cannot
fail (D052's conflict gate), a check over an empty denominator (D052's null gate, D053's H4), a
check reading a field that does not exist (D058), and now a check on a path that cannot be
reached. In every case the code looked like it was checking something.

**It cost eleven hours of wall-clock and nothing else** — the labeller's resume (D043) keeps the
50 finished clips, so the re-run starts at 51.

**Reverses if:** nothing. This is a defect record.

## D064 — Second fresh-context review: the fixes needed fixing

2026-09-07. A second review, from a context that had not seen the first round, given the diff
since D052 and pointed specifically at **the fixes** rather than the original code. It returned
twelve findings. Every one is real; all are addressed. The pattern is the point: a fix is new
code, and this project's own defect classes reappeared inside the corrections for them.

**Destructive, and live.** `--record-not-attempted` still wrote `flow_null_rate=0.0` with no
boxes after D054 made that field null-when-nothing-was-boxed. The validator refused the first
record — *after* the enclosing `with` had opened both output files in mode `"w"` and truncated
them. At its default `--out-dir` the flag deleted the pilot's 194 records and wrote nothing.
448 tests and `mypy --strict` were green because nothing exercised the flag.

**The H4 guard was wrong in both directions.** D053 added `evaluable` to stop H4 being confirmed
by a corpus with no within-factory information, and tested `between_factory > 0` — the
*numerator*. H4 is a ratio, so what must exist is the denominator. A **measured** within-factory
variance of zero still gave ratio infinity and **H4 HOLDS**, which is D053's own defect one term
over; and a measured between-factory variance of zero — a clean falsification — reported NOT
EVALUABLE. The test that should have caught it built a corpus with identically-valued workers
and asserted H4 holds, encoding the defect.

**A guard that could not fire.** The new `--fps` flag made resume compute its plan at the
requested rate while `--out` still defaulted to the 4 Hz file, so `--fps 8` marked every clip
partial and `drop_partial_clips` kept nothing. The first fix read the `fps_sampled` field —
added in the same change that created the hazard, so absent from every label file written
before it. **Tested on a copy, which is the only reason this is a paragraph and not an
incident**: the copy went from 462,437 rows to 3,467. The rate is now derived from instant
spacing, which every row has ever carried.

**A verdict from a partial pilot.** `score_hal` wrote `h2c.json` as `HOLDS` over whatever speed
records it was handed. The 91-of-97 run would have published a pre-registered gate from 94% of
the pilot; that the six missing were noticed (D060) was operator discipline, not a check. It now
compares against the manifest and writes `UNTESTED` when short.

**And four more gates that could not fail**, in the same shapes this project keeps producing:
`count_conflicts`'s only check summed three branches and compared them to their own total — an
identity, in a file written to close exactly this class; two passes in the labeller spelled out
`or not clips` and `total == 0 or`; and `verify_labels`'s revision check tripped on
`len(revisions) > 1`, which an empty set never satisfies, so D058 made the printed line honest
and left the verdict passing on nothing.

**Also fixed:** the detector's `expected` set was built from one invocation's manifest slice
rather than the whole manifest, so sharded onto a shared `--out` it would delete other shards'
completed clips; `CONTRACTS.md` had no v1.5 changelog row and its header claimed a freeze date
that v1.5 does not have; the validator forbade a transitions estimate's floor but not its peak
ratio, though the contract forbids both; a `Counter` lookup meant a measured zero was absent
from the conflicts artifact rather than recorded as zero; and a box dropped under D022 was
reported as "no detected hand box", attributing a labeller disagreement to the detector.

**What the review found clean, and checked rather than assumed:** the debounce fix (exhaustive
over every series up to length 9), the unit arithmetic end to end, D056's fix visible in the
data, and D059/D061/D062 against their artifacts.

**Reverses if:** nothing. This is a defect record.

## D065 — Third review: one of D064's fixes was worse than the defect it replaced

2026-09-07. A third fresh-context review, scoped to D064's ~500 lines and pointed at the fixes.
Eight findings. Three of the ten claimed fixes were wrong or incomplete, and **one made the
situation worse**. The empirical result across three rounds is now unambiguous: in this
codebase, a fix is where the next defect is.

**The one that got worse.** D064 diagnosed `--record-not-attempted` as *"deleted the pilot's 194
records **and wrote nothing in their place**"* and fixed only the second clause. The truncation
was untouched. So at its default `--out-dir` the flag went from crashing on record one — leaving
two empty files and an obvious incident — to **succeeding**: it now replaces the pilot's measured
records with placeholders, and the next `score_hal` reads 97 records with no boxes and publishes
H2c as **FAILED**. A pre-registered hypothesis falsified by a stage that never ran, written to
the file the card reads. A silent success is worse than the crash it replaced, and D064's own
wording contained the clue it did not follow.

Fixed twice over: the writer refuses a non-empty target, and `score_hal` treats an all-
`no_detector` speeds file as UNTESTED, because a stage that did not run cannot falsify anything.

**The one that did nothing.** D064 claimed to rebuild the detector's `expected` set "from the
whole manifest, not this invocation's slice". Both lines are `list(iter_clips(ROOT /
args.manifest, args.corpus_rev))` — the same call with the same arguments. The manifest was
parsed twice and nothing changed. `run_detector` has no shard flag, so a "slice" does not exist;
sharding is by passing a different `--manifest`. **The real hazard was the clip the manifest does
not name**: `expected.get(cid)` returns None for a clip another shard wrote into a shared
`--out`, so it never matched, landed in `partial`, and had its rows deleted. That is now fixed —
in both scripts, because `run_labeller` had it too.

**The one that recreated the error it was fixing.** The new `no_box_reason` used
`box_is_contradicted`, which is true for `hands_visible is None` as well as `0`. So a frame the
labeller could not read got a reason claiming the labeller *reported no hand* — 8,750 of the
pilot's samples, 43% of the drops. `resolve_conflicts` counts those two apart twelve lines below
the function that conflates them, and `docs/BENCHMARK.md` gives them separate rows for exactly
this reason.

**A false refusal is a defect too.** D064 made `verify_labels` fail when no row carries
`corpus_rev` — and detections, by D058's explicit decision, carry none and never will. A
complete, correct artifact could no longer pass. The requirement now keys on what the file is.

**Also fixed:** `score_hal` compared record *counts* to manifest counts, so a file missing one
clip and carrying one foreign clip read as complete; `rate_of` inferred from the first two
instants and failed three ways (a single-row first clip returned None and left the original
hazard open, a gap doubled the inferred rate, disorder gave nonsense) and now takes the modal
spacing, refusing outright when the rate is undecidable; the new refusal test asserted only an
exit code that `main` also returns for a missing probe; and `count_conflicts`'s docstring claimed
equivalence with a number it had deliberately narrowed.

**What three reviews have established about this project's failure modes**, all now in HANDOFF:
a gate that cannot fail; a check over absent data; a rule fixed at one of its consumers; a claim
the artifact does not support; and — the one only a second look at a fix can find — **a repair
that reads its own diagnosis too narrowly**.

**Reverses if:** nothing. This is a defect record.

## D066 — Fourth review, and the stopping rule that ended the cycle

2026-09-07. A stopping rule was declared **before** the fourth review ran: it would be the last
unless it returned something BLOCKING. It returned four SERIOUS and four MINOR findings and
**nothing blocking**, so the review cycle ends here. The rule governed reviewing, not repair —
the SERIOUS findings are fixed below, and no fifth review was dispatched.

Declaring it in advance mattered, and for the reason this project declares anything in advance:
a reviewer told it is the last one has an incentive to inflate severity to justify another
round, and an author who has just been shown three rounds of his own defects has an incentive to
keep going until a round comes back clean — which, at rising per-line defect density, it may
never do.

**The one that re-armed D065's own headline.** `score_hal`'s `measured` guard used `any`. Pool
one measured shard with a `--record-not-attempted` file and `any` is satisfied by the real
records, while the placeholders' zero coverage drags the aggregate under the floor — publishing
H2c **FAILED** from clips where no detector ran. That is the defect D065 opens with, surviving
inside D065's fix for it. Now `all`, over the manifest's clips only.

**A subset test that opened the other half.** Completeness became `wanted <= set(speeds)`, which
fixed the missing-clip case and permitted a file holding *foreign* clips to pass as complete —
while the aggregate still summed every record in the file. A per-factory sub-manifest against
the pooled pilot would have published a gate computed over clips it does not name. The aggregate
is now taken over the manifest's clips.

**A guard that refused correct work.** `rate_of`'s modal-gap rewrite rounded the gap, so
`1/round(1/fps, 6)` disagreed with `fps` wherever the period does not terminate in six decimals:
6 Hz inferred as 5.999988, 3 Hz as 3.000003. The guard then refused to resume a file the run
itself had written. It is exact at 4 and 8 Hz, which is the only reason the pilot never hit it.

**A guard that refused itself.** `--record-not-attempted` tested file *size*, so it refused its
own placeholders, and the remedy it printed — "use a different `--out-dir`" — is wrong, because
`results/pilot` is where the card reads. It now inspects the records: overwriting placeholders
with placeholders is the flag working; overwriting a measurement is not.

**Five of six behaviours had shipped untested**, and two of the four SERIOUS findings were in
those paths. `tests/test_guards.py` closes that: each guard is exercised, including the
non-dyadic rates and the foreign-clip rule.

**Recorded and not fixed**, per the stopping rule: the provenance gate keys on the substring
"detection" anywhere in the filename, so `labels_detection_test.jsonl` would skip the check; the
undecidable-rate refusal blocks the one state resume exists for rather than dropping that clip
and re-reading; and `rate_of` reads only the first clip, which a shared output file now makes
write-order dependent. None changes a published number.

**Four reviews, 42 findings, every round inside the previous round's fixes.** The density rose
per line each time — 14 in ~6,200 lines, 12 in ~1,200, 8 in ~500, 8 in ~330 — because a fix is
denser in risk than the code it repairs. That is the number worth carrying forward, not the
total.

**Reverses if:** nothing. This is a defect record.

## D069 — H1b holds on the pilot; H1 stays open because its other half is unfunded

2026-09-07. The verdicts are the publishable part; the values stay in `results/pilot/` (D018).

**H1b HOLDS.** Duty cycle at 4 Hz agrees with duty cycle at 8 Hz within the pre-registered
0.02 mean absolute difference, over the 93 of 97 pilot clips both rates scored `ok`. The other
four are excluded by `docs/RUBRIC.md`'s 10% unreadable ceiling at one rate or the other — a
legitimate exclusion, and distinct from a clip whose rows are absent, which is what the
completeness guard refuses to average over.

**This is the half of H1 that needs no second labeller**, and that is exactly what makes it
worth having: the same probe scores both rates, so the comparison isolates the sampling rate
from the label source. Duty cycle is not an artefact of sampling at 4 Hz rather than 8.

**H1 remains UNTESTED, not HOLDS.** H1a — agreement across *label sources* — needs a judge, and
the budget for one is $5 against a design that needs more. A conjunction with an unmeasured part
is unevaluated, never satisfied. The card says so.

**What H1b's passing does not license.** It says the rate does not move the number. It says
nothing about whether the number is right: the probe's own fidelity is 0.6933 against a
pre-registered ≥0.90 (`docs/METHOD.md` E3, from the sibling's published negative result), and
H1a exists precisely because a labeller can be stable and wrong. A duty cycle that is stable
across rates and biased at both is exactly what this pilot cannot distinguish, and H1a is the
test that would.

**Two verdict rules were corrected while this number did not yet exist**, which is the only
window in which either could be corrected honestly: the conjunction now lets a falsified part
falsify its parent (D067), and the H1b statistic now covers the pilot or reports nothing
(D068's completeness guard). The second refused a verdict from 66 of 97 clips on its first real
use, and the diagnosis that followed is D068.

**Reverses if:** the labels are withdrawn on the D040 standard, or a judge lands and H1a
falsifies H1 — in which case H1b's holding is a fact about sampling that survives H1's failure.

## D070 — The 0.18 plateau is a stage, not an asymptote

2026-09-07. Found while checking whether D044's finding is solid enough to publish outside this
repository — which is the standard a claim should meet before it is offered to anyone else.

D044 and D059 say both estimators "land on `hand_distance / background_distance`" above the
tracking knee. The tables are literally correct — each figure names the scale it was measured at
— but the prose overstates where it holds. Reading every collapsed gain in
`results/flow_gain_by_resolution.json` and `results/flow_gain_raft.json`:

| decode | collapsed gains, increasing displacement |
|---|---|
| 480x270 | 0.221 0.171 0.185 0.194 0.168 0.181 |
| 960x540 | 0.202 0.232 0.177 0.187 0.196 **0.055** |
| 1440x810 | 0.204 0.199 0.153 0.190 0.175 **0.075 0.045** |
| 1920x1080 | 0.198 0.194 0.106 0.163 **0.071 0.035 0.039** |

The depth ratio is 0.18, and the gains sit on it for a *range* of displacements — then fall
below it as displacement grows further. So there are two regimes past the knee, not one:

1. **The estimator tracks the background instead of the hand.** Gain ≈ 0.18, because the
   background is what the window sees once it smooths across the depth discontinuity. This is
   the regime the pilot's speeds sit in and the one the finding is about.
2. **The estimator tracks nothing.** Gain falls toward zero, well below the depth ratio,
   once the displacement exceeds its search range outright.

The mean-of-last-three figures quoted in D044's table are therefore not comparable across rows:
480x270's average lands on the plateau because that row never reaches regime 2, while 960x540's
would be dragged to 0.146 by a single point that has. **Each is right about its own scale and
they should not be read against each other**, which the table's phrasing invited.

**Nothing downstream moves.** D050's decode choice was made on where the *knee* is, not on the
plateau's value, and the knee is unchanged. D059 chose Farneback on cost and on the A14 column,
neither of which uses the plateau. The pilot's speeds sit in regime 1 throughout.

**Reverses if:** nothing. This is a precision correction to two entries' prose.

## D071 — W9 releases the synthetic instrument work only, while the corpus stages stay blocked

2026-09-08. `PLANNED-PATHS.txt` has carried a `# W9 -- release` comment since W0, but
`docs/WAVES.md`'s table stops at W8 and no wave ever defined what a release contains. Deciding
that now, with the corpus blocked, is the honest order: the scope is fixed before the
publication exists rather than drawn around whatever happened to be finished.

**Decision.** W9 publishes the flow-gain measurement and the generator that produces it, and
nothing derived from the corpus. Concretely it ships `results/a14_translation_floor.json`,
`flow_benchmark.json`, `flow_displacement_gain.json`, `flow_gain_raft.json` and
`flow_gain_by_resolution.json`, plus `src/cyclegraph/signal/synthetic.py` and the sweep in
`scripts/measure_flow_gain.py`, as a Hugging Face dataset, a static Space and one essay.

**What it does not ship, and why each is a separate reason.**

- `results/decode_probe.json` holds rates over pilot-factory clips. No identifier appears in it,
  but `docs/ETHICS.md` says the pilot's gates publish pass or fail only, and this file publishes
  values. The edge is not worth standing on.
- `results/probe_manipulation.joblib` and `results/probe_fidelity.json` are withheld for two
  independent reasons, either of which is sufficient. `docs/MODEL_CARD.md` states that cyclegraph
  releases no model and v1 will not; publishing would contradict a standing document rather than
  amend it. And nothing in this repository or in `../vernier` states whether that sibling's judge
  labels or their derivatives may be redistributed — `docs/LINEAGE.md` records what is inherited
  and is silent on onward distribution. No permission and no prohibition is an unaddressed
  question, not a licence.
- Every pilot number, per D018.

**The release must say what it is not.** The corpus result does not exist. A reader who finds a
Hugging Face dataset under this project's name will reasonably assume the measurement ran, so
each surface states plainly that the corpus stages are blocked on cost and on one human step
(`docs/BLOCKED.md`) and that what is published is an instrument check.

**One thing the export has to get right.** `flow_displacement_gain.json` and
`flow_gain_raft.json` were measured on the 0.25 s pair baseline that D045 replaced;
`flow_gain_by_resolution.json` is on the clip's own rate. The pixel displacements and gains are
identical either way — the interval only rescales the `true_speed_mm_s` column, by 7.5x — so the
two estimators are comparable on displacement and are **not** comparable on mm/s.
`flow_benchmark.json` already warns that a result without a `pair_baseline` field is not
comparable. The published tables are therefore keyed on `hand_displacement_px`, carry
`pair_interval_s` on every row, and the card says which files share a baseline.

**Reverses if:** the corpus stages unblock and a real measurement exists to publish, in which
case W9's scope is superseded by a release that reports it — this synthetic work would then be
reported alongside as the instrument check it is, not replaced by it. Also reverses if
`../vernier`'s redistribution question is settled in writing, which would reopen the probe on
its own merits against `docs/MODEL_CARD.md`.

## D072 — W9's fresh-context review: two pilot leaks, and what the release actually ships

2026-09-08. The review `docs/WAVES.md` requires ran against the built release rather than
against the plan, and returned 22 findings. Two were leaks of the kind D018 exists to prevent,
and both were inside D071 — the entry written three commits earlier to fix this exact scope.
That is failure shape 5 in `docs/HANDOFF.md`: a repair read too narrowly.

**Leak 1: `docs/RUBRIC.md` was copied verbatim into the release.** Its v1.5.0 amendment reads
"measured on 120 pilot frames it reached 676 px at 960x540", and its D045 entry names the
corpus's actual clip durations. Both are pilot values. The file is no longer copied; the
benchmark card carries the argument and needs none of it.

**Leak 2: `results/flow_benchmark.json` is a pilot measurement.** `scripts/bench_flow.py`
defaults its manifest to `results/pilot/clips_factory_001.jsonl` and decodes real shards, and
D059 records the run as "200 real pilot pairs from 20 clips". So `pairs`, `pairs_per_s`,
`pairs_per_s_unbatched`, `pairs_per_s_batched_8`, `flow_null_rate` and `device` are pilot values.
They shipped in three places: a verbatim copy of the file, a dataset config, and a block in
`space/data.json` that `space/index.html` never referenced — a leak with no reader.

The file is no longer copied and the config now carries only the A14 residual columns, which
`bench_flow.py:_a14_residuals` computes on a rendered scene at seed 11 with no corpus frame.
`clears_null_ceiling` stays, because a pass/fail is what `docs/ETHICS.md` permits the pilot to
publish; the rate behind it does not.

**The gate that should have caught both did not exist.** `scripts/validate.py`'s identifier gate
runs over git-tracked `results/`, and both release trees are gitignored because they are derived,
so `docs/WAVES.md`'s W9 exit condition — "every shipped byte passes the identifier gate" — was
true of nothing. `tests/test_release_leakage.py` now builds both trees and checks them. It
catches identifiers, which were never the problem, and pilot **values**, which are the problem
and cannot be recognised by shape: it names the fields and figures known to be pilot-derived.
Verified against the pre-fix bytes — the gate fires on `676` and `120 pilot` in `RUBRIC.md` and
on four field names and two figures in `flow_benchmark.json`.

**What W9 ships, corrected and complete.** D071 listed five result JSONs plus `synthetic.py` and
the sweep; the release also ships `signal/gain.py`, `signal/ports.py`, `scripts/run_gain_test.py`
and copies of `docs/BENCHMARK_CARD.md` and `docs/ETHICS.md`. It does **not** ship
`docs/RUBRIC.md`, `results/flow_benchmark.json`, `results/decode_probe.json`, the manipulation
probe, or any pilot value.

**Findings worth recording beyond the leaks.** The knee was taken as the largest displacement
above threshold anywhere in the sweep, so a curve collapsing at 20 px and recovering at 60 px
was passed at 20; it is now the last point before the first collapse. `verdict()` returned
UNTESTED above the sweep but PASS below it, though raft-small really does under-recover small
motion — gain 0.3019 at 2.849 px. The sweep translates the **camera**, and every surface said
the hand moved; the distinction is load-bearing, because the 0.18 floor is the background's
speed under ego-motion and a static camera with an independently moving hand would put the floor
near zero instead. The comment that said so was deleted when the sweep moved into `gain.py`.

**Reverses if:** a later review shows a published figure here is still pilot-derived, in which
case the release is withdrawn rather than patched — the leak would then be the second of its
kind and the scope, not the bytes, would be what is wrong.

## D073 — The release directory is rebuilt, not updated, and the tests could not have found that

2026-09-08. D072 removed `docs/RUBRIC.md` and `results/flow_benchmark.json` from the release for
carrying pilot values. Listing the real `hf/dataset/` afterwards, both files were still in it.

`export()` only ever wrote files. It never removed one, so everything a previous build shipped
survived every later build. Publishing from that directory would have carried both pilot leaks
out with the fix landed and the suite green.

**Every test missed it, and the reason is the interesting part.** They build into a fresh
`tmp_path`, where a stale file cannot exist. That is failure shape 1 in `docs/HANDOFF.md` —
a gate that cannot fail — arriving through the fixture rather than through the assertion, which
is a shape this project had not seen before. The test now seeds the output directory with the
two files that actually survived and asserts a rebuild removes them.

`export()` now `rmtree`s its output directory first, and the vendoring step deletes the
`__pycache__` the harness import produced, which was also shipping.

**Reverses if:** the staging directory ever needs to hold something the exporter does not
generate, which would make a wipe destructive. Nothing does today, and a release directory that
holds hand-placed files is not reproducible anyway.

## D074 — The Space adopts the CV design system, and becomes interactive rather than static

2026-09-08. Caio's call: the Spaces should read as one family, and the family is the design
system behind `caio.theodoro.dev` that `../vernier/space` already follows. This supersedes the
visual direction taken when the Space was first built, which deliberately avoided vernier's
palette in favour of a dark plate — a defensible choice for a page seen alone, and the wrong one
for a page seen next to its siblings.

**What the system fixes.** One light theme, no dark mode and no toggle. White ground under a
36px graph-paper grid fading to solid over the bottom half. Plus Jakarta Sans throughout with
Geist Mono for data; hierarchy comes from weight and letter-spacing, not from a second family.
Series palette `#c93d1e`, `#4361ee`, `#1f7a3d` with `#a3a3a3` for a reference that carries no
identity.

**The semantic mapping.** vernier's rule is vendor numbers in ink, measurements in signal. The
analogue here: the reference is neutral and the measurement is signal, so **true flow is ink,
recovered flow is `#c93d1e`, the second estimator is `#4361ee`, and the depth ratio is the
neutral grey reference line**.

**One rule of the system was being broken.** `../../cv-related/cv/src/lib/diagramTheme.ts`
records that the palette's worst colour-vision pair sits at ΔE 7.1 protan, inside the 6–8 band,
and states that identity is therefore never carried by colour alone — every series must carry a
direct value label. The first version of the gain chart distinguished the two estimators by
colour and a legend. Every point now carries its value in the system's own number format, and
every line its name at the line end. A test asserts it, because this is an accessibility floor
rather than a preference.

**What is deliberately not copied.** The CV site defines no `:focus-visible` styles and respects
no `prefers-reduced-motion`; both are kept here, as the source's own reading suggests. And its
number format strips the leading zero below one, which is used for chart ticks and value labels
and **not** for tables or readouts: a figure a reader might trace back to `results/` is shown at
full precision rather than rounded for style.

**Interactivity, which is the other half of the brief.** Five controls, each answering a question
the static page could only assert: a scrubber over all nine displacements with a live gain
readout, so the divergence is watched rather than described; estimator toggles and a decode
selector on the curve, with per-point tooltips; a calculator taking hand distance, background
distance and operating displacement and returning the harness's own PASS/FAIL/UNTESTED verdict;
a resolution table whose rows drive the curve; and a rotation slider reporting what a given head
motion spends of the pre-registered error budget.

The quiver export now covers every translation in the published sweep rather than three sampled
ones, which is what makes the scrubber possible; `space/data.json` grows to 388 kB and stays
derived and gitignored.

**Reverses if:** the CV system changes, in which case this page follows it rather than keeping a
fork — the whole point of the decision is that these pages are read together.

## D075 — The repository's hard wrap became a paragraph break every ninety characters

2026-09-08. The published article's spacing was wrong, and the cause is a mismatch nothing in the
publish path could see. `writing/flow-is-not-hand-speed.md` is hard-wrapped at about 95
characters, which is right for a file reviewed as a diff. `ntn pages create` makes **one Notion
block per source line**. So a paragraph wrapped over four lines became four Notion paragraphs,
and a sentence that ended just past the wrap column left a block holding one word: "signal.",
"crosses.".

Every check passed. The markdown was valid, the structure survived — 9 H2s, 4 tables, the chart
block — and every number in it traced to `results/`. The defect was in none of those, which is
why reading the retrieved markdown did not show it either: `ntn pages get` prints blocks one per
line, so a body of correct paragraphs and a body of shredded ones look identical coming back.
Only the block list showed it.

**The wrap is undone at publish time rather than removed from the source.**
`scripts/export_notion_body.py` joins prose into one line per paragraph and leaves every
line-structured block alone — headings, table rows, fenced code, list items and blockquotes —
because joining any of those destroys it. It also drops the H1, since the Blog data source's
`Title` property carries it and leaving it in prints the title twice.

**The regression test had to be written twice.** The first version flagged any short paragraph,
which failed on three the essay wants — including the one-line beat "0.18." that opens a section.
A short paragraph is not the bug. The bug is a *continuation*: the tail of a sentence broken at
the wrap column, which starts mid-sentence and therefore in lowercase. The test now asserts the
raw source still contains continuations, so that it proves something, and that the exported body
contains none.

**Reverses if:** `ntn` starts folding hard-wrapped lines into paragraphs itself, in which case
the unwrap becomes a no-op rather than a fix, and the script should be deleted rather than left
to run on input it no longer changes.

## D076 — The instrument check goes out as a short paper, with a seed spread, and three single-seed claims are retracted

2026-11-23. Nothing in `docs/PRE-REGISTRATION.md` changes, and no earlier entry is edited.

**What was done.** `paper/cyclegraph.tex` (built with `tectonic`; the PDF and `.bbl` are committed
and the source builds on arXiv's toolchain) reports the flow-gain instrument check and nothing
about the corpus. Every number in it is a macro written by `scripts/export_paper_tables.py` from
the committed result files, the measurement card or a code constant; `tests/test_paper.py` fails on a stale
generated file, a bare number in the prose, an undefined macro, a doubled backslash, an uncited
reference, and, when `pdftotext` is present, a PDF whose text has lost a number, a citation, a table
or a figure. The last class is the one that cost vernier an abstract while its build stayed green.

**What the seeds found, and what it retracts.** The published curves were one texture seed. The
sweep was repeated over 20 seeds (11 for RAFT-small) by `scripts/measure_flow_gain_seeds.py`, into
`results/flow_gain_seeds.json`; seed 11 reproduces the published files exactly. The shelf at the
depth ratio survives for both estimators. Three readings of seed 11 do not, and
`docs/RETRACTIONS.md` R1 to R3 carry them: a cliff that is really a transition whose location moves
with the texture; a "measured optimum" at 960x540 that the seed ranges do not separate from 480x270;
and RAFT-small "holding full gain" at 34.2 px. D050's choice of 960x540 stands where it rests on the
physical speed at which the larger decodes collapse, and does not stand where it rests on 960x540
beating 480x270. The published essay, Hugging Face dataset card and Space still carry the single-seed
reading; the essay and the repository's card now say so, and the hosted copies were not edited.

**What was found wrong elsewhere, and fixed.**

- `README.md`, `AGENTS.md` and `docs/HANDOFF.md` said the detector and labeller had not run and that
  no exposure number exists. The pilot ran (D061, D069). No exposure value exists; the card carries
  the verdicts. The README also listed a corpus distribution and a set of verifiable results as what
  the project claims, where one is not produced and most are untested. Both corrected.
- The README and essay called the vendor's number a per-frame figure. The vendor's own card
  publishes one aggregate over 10,000 randomly sampled frames labelled once by `gemini-2.5-flash`,
  with no interval and no human label. `results/vendor_claim.json` records what the page says, with
  the retrieval date and the card's hash. Statements about the vendor are scoped to that.
- `mypy --strict` failed on a fresh install, because current OpenCV ships types and the `type:
  ignore` in `flow_farneback.py` became unused. The last CI run was green on 2026-09-20 against an
  older install; a rerun would have been red. The ignore now tolerates both.
- The pre-registration's ordering is evidenced by commit ancestry only. The repository became public
  on 2026-09-08, after the one-factory pilot, and there is no signed tag, registry entry or
  third-party timestamp. `results/provenance.json` records this and the paper says it. A signed tag on
  the freeze commit now would date the tag, not the freeze, and is not made.
- The novelty gate (`docs/SURVEY.md`, run 2026-09-05) was rerun on 2026-11-23: the three PubMed
  queries return the same counts and an arXiv phrase query for "hand activity level" returns none.
  Still a search result, not a proof of absence.

**The deposit.** A Zenodo draft of the paper was prepared on 2026-11-23 and left unpublished; the
owner publishes it. When it is published, its Zenodo created time is the real date and a later entry
records the DOI. The publication date field reads 2026-11-23, the day the paper was first public on
`main`. The deposit is a deposit of a paper. It is not the registration clock: it dates nothing about
`docs/PRE-REGISTRATION.md`, and the deposit of the registration outside GitHub is still owed.
`.zenodo.json` is generated from the paper by `scripts/export_zenodo_metadata.py` and a test holds
the two together. No release or tag exists for the paper.

**Not done, and why.** The corpus measurement (blocked on cost, `docs/BLOCKED.md`), the Ego4D control
(a licence acceptance), any expert score (permanently blocked), and any real-video test of the flow
check, which needs decoded corpus frames. Nothing here is a claim about the corpus.

**Reverses if:** the seed arm is shown to differ from the published sweep other than by texture (the
two would then be re-measured under one definition), or the paper is withdrawn from Zenodo, in which
case the repository's copy stays and says it was withdrawn.

## D077 — The short paper is deposited on Zenodo; the deposit is not the registration clock

2026-11-23. This supersedes D076's wording that the draft was "prepared" and awaiting the owner; it
does not edit D076.

**The deposit.** `paper/cyclegraph.pdf` (12 pages, the file built from commit 7849d02) is Zenodo record
24455090, DOI 10.5281/zenodo.24455090; the DOI for all versions is 10.5281/zenodo.24455089. The record was
created at 05:20 UTC on 2026-11-23 (Zenodo's own timestamp) and published the same day after the owner
said to publish. The publication date on the record reads 2026-11-23, which is also the day the paper
first appeared on `main`, so the field and the first public release agree and nothing is back-dated.
The file's md5 is 1373d15bfb7dcaf2c22c9f0847112646, the same as the PDF in the repository.

**What is on the record.** The PDF; type preprint; version string `paper-v1`; CC BY 4.0, set in Zenodo's
metadata only; the author with the owner's ORCID and no affiliation; the abstract with "Not peer
reviewed"; the 24 entries of `paper/refs.bib` as reference strings, as the bibliography has them; the
repository and the Hugging Face dataset as supplements; and the sibling audit and seven arXiv papers as
cited works. `.zenodo.json` and `CITATION.cff` hold the same metadata, and the README names the DOI. The
repository tag is `paper-v1.0` while the Zenodo version string is `paper-v1`; the two name the same file.

**Not the registration.** This is a deposit of a paper written after the instrument check ran. It dates
nothing about `docs/PRE-REGISTRATION.md`, whose only timestamp is the weak one D076 states: commit
ancestry in a repository that became public on 2026-09-08, after the pilot. The deposit of the
registration outside GitHub is still owed.

**Reversal.** The file cannot change; the metadata can. A later entry corrects any statement on the record
found wrong, and a corrected paper goes up as a new version under the concept DOI, with the earlier
version left in place and the reason recorded here. If a published figure is found to be wrong, the
correction goes in `docs/RETRACTIONS.md` first.

## D078 — Post-hoc v2 instrument-check experiments planned before running

2026-11-23. Nothing in `docs/PRE-REGISTRATION.md` changes, and no earlier entry or result artifact is
edited. Every experiment below is post hoc, synthetic, zero-spend, and touches no corpus frame and no
pilot value (D018, `docs/ETHICS.md`).

**Why.** A structured critique of `paper/cyclegraph.tex` (v1) identified five concrete gaps in the
instrument check that are testable locally without corpus access or GPU spend: (1) v1 inferred
background capture from the box-median gain landing on the depth ratio rather than observing and
quantifying the pixel-level flow field inside the hand box; (2) v1 tested only camera translation over
a static scene and lacked a static-camera, moving-hand control; (3) v1 varied only texture seed while
leaving depth ratio, hand bounding-box size, motion blur, and sensor noise fixed; (4) v1 tested only
two estimators (Farneback and RAFT-small); and (5) real egocentric clip displacement distributions
were unmeasured.

**What is run (`scripts/measure_flow_gain_v2.py`, writing `results/flow_gain_v2.json`), fixed before
seeing any outcome:**

- **Experiment A — Direct flow-field observation.** At 960×540 under the nominal corpus lens
  (`Z_hand = 0.45 m`, `Z_bg = 2.50 m`), evaluate all four estimators below at `t ∈ {0.01, 0.02, 0.03,
  0.06} m` (11.4, 22.8, 34.2, 68.0 px) over 20 texture seeds for classical estimators (`0..19`) and 11
  seeds for neural estimators (`0..9, 11`). Inside the hand box, record: (i) fraction of pixels whose
  estimated flow vector is closer in L2 distance to the true background flow than to the true hand flow
  (`frac_closer_to_bg`), (ii) fraction strictly within `0.25 × ||v_hand - v_bg||` of the background
  vector (`frac_locked_bg`) and of the hand vector (`frac_locked_hand`), (iii) median cosine similarity
  to true hand flow (closing v1's direction-blindness gap), (iv) median endpoint error against hand
  and background truth, and (v) the actual pipeline ego-motion-subtracted residual RMS (`ego_motion` +
  `residual_rms_px`) relative to true residual. Save seed-11 1D centerline profiles and 2D vector grids
  at 11.4, 34.2, and 68.0 px for direct visualization.
- **Experiment B — Moving-hand, static-camera arm.** Matched backward-warped pairs at 960×540 on the
  nine-point displacement grid (`TRANSLATIONS_M`), identical hand displacement inside the box, and
  stationary background `(0, 0)` outside, across all four estimators and the same seed counts.
  *Prediction written before running:* once an estimator loses the hand under a static camera, post-knee
  gain falls toward `0` rather than `0.18`, isolating ego-motion background capture from generic
  large-displacement collapse.
- **Experiment C — Additional estimators and multi-seed A14 residuals.** Add two distinct estimators:
  OpenCV Dense Inverse Search (`DISOpticalFlow_create(PRESET_MEDIUM)`, Kroeger et al. 2016; 20 seeds on
  the 9-point grid and fine grid) and `torchvision`'s `raft_large` (`Raft_Large_Weights.DEFAULT`,
  Teed & Deng 2020; 11 seeds on the 9-point grid). Record a CPU-vs-MPS parity check for RAFT-small on
  seed 11. Measure the 1° A14 rotation residual at 960×540 over 11 seeds (`0..9, 11`) for all four
  estimators against exact geometry.
- **Experiment D — Controlled parameter sweeps (960×540, ego-motion, Farneback and DIS over 10 seeds
  `0..9`, RAFT-small over 5 seeds `0..4`).**
  1. *Depth ratio:* `Z_hand = 0.45 m`, `Z_bg ∈ {0.90, 1.50, 2.50, 4.50} m` (ratios `0.50, 0.30, 0.18,
     0.10`). *Prediction:* post-knee shelf tracks `Z_hand / Z_bg` linearly across all four ratios.
  2. *Hand bounding-box size:* scale factor `{0.5, 0.75, 1.0, 1.5, 2.0}` × 85 mm hand breadth.
     *Prediction:* larger boxes delay the half-crossing displacement and smaller boxes collapse earlier.
  3. *Motion blur:* horizontal 1D box-car kernel `{0, 5, 11, 21}` px applied to both frames.
  4. *Sensor noise:* additive i.i.d. Gaussian noise `σ ∈ {0, 5, 15, 30}` (intensity levels 0–255).

**What is NOT run here, and why.** A check of the local workspace confirms zero publishable real
egocentric video clips exist on disk; pilot-factory clips remain strictly withheld under D018 and
`docs/ETHICS.md`. Measuring empirical inter-frame displacement distributions on real egocentric footage
is therefore deferred and specified in `docs/DESIGN-V2.md`.

**Reverses if:** a rendering or metric defect is found in `scripts/measure_flow_gain_v2.py`, in which
case `results/flow_gain_v2.json` is regenerated or superseded under a later entry and every affected
figure and table in the paper is rebuilt from it.

## D079 — Results of the D078 post-hoc v2 experiments: background capture directly observed, static-camera arm refutes invariance of the crossing, and four-estimator + sweep results

2026-11-23. Figures are from `results/flow_gain_v2.json`, generated by `scripts/measure_flow_gain_v2.py`
after D078 was committed (`855938f`). All results are post hoc, synthetic, zero-spend, and touch no
corpus frame or pilot value. Every single measurement across all arms returned a finite, non-null
field. RAFT-small on MPS reproduced CPU on seed 11 with a maximum absolute gain difference of
`0.000000`.

- **Experiment A (direct flow-field observation, 960×540, ego-motion):** Mechanism confirmed
  directly at the pixel level. At 11.4 px, 75.2%–84.7% of inside-box pixels lie within 25% of the
  true hand flow (median EPE to hand 0.1–0.3 px; cosine similarity 1.000; pipeline ego-motion-subtracted
  residual recovers 89.5%–93.9% of true residual). At 68.0 px (on the shelf), 89.4%–98.0% of inside-box
  pixels are closer to background flow than hand flow, and 73.7%–98.0% are strictly locked within 25%
  of the background vector (0.0% locked to the hand for Farneback, DIS, and RAFT-large; 7.4% for
  RAFT-small). RAFT-large locks onto the background to within 0.1 px median EPE (vs 55.8 px to the
  hand), collapsing the actual pipeline ego-motion-subtracted residual to 3.83 px against a true
  58.59 px (6.5% recovery; 14.2% for Farneback, 19.7% for DIS, 21.1% for RAFT-small).
- **Experiment B (static-camera, moving-hand control, 960×540):** Two outcomes — one confirming
  D078's prediction, one refuting v1's prose claim that the crossing would be unchanged. (1) Under a
  stationary background, the 0.18 shelf vanishes across all four estimators: post-68 px median gain
  falls to 0.0007 (RAFT-small), 0.0002 (RAFT-large), 0.058 (Farneback), and 0.092 (DIS-medium),
  proving the 0.18 shelf is ego-motion background capture. (2) Contrary to v1's untested statement
  that the crossing is unchanged, the half-crossing shifts earlier for every estimator when the
  background is stationary: Farneback 29.4 → 24.7 px, DIS-medium 42.2 → 34.5 px, RAFT-small 40.4 →
  39.0 px, RAFT-large 40.0 → 31.0 px. Removing background ego-motion increases the velocity jump
  across the hand-box boundary from `0.82 d` to `1.00 d`, so the crossing tracks boundary jump
  magnitude rather than absolute hand displacement alone.
- **Experiment C (additional estimators and multi-seed A14 residuals):** Both new estimators land on
  the same geometric shelf: DIS-medium crosses 0.5 at 42.2 px (sd 7.7, 20 seeds) with shelf 0.19
  (sd 0.02); RAFT-large (5.3M params, 5× RAFT-small) crosses 0.5 at 40.0 px (sd 3.1, 11 seeds) with
  shelf 0.18 (sd 0.001). Scaling RAFT does not prevent background capture, though it resolves
  RAFT-small's sub-floor A14 rotation residual: over 11 seeds against exact geometry (1.15 px),
  mean A14 residuals are 1.22 px (Farneback), 1.22 px (DIS), 1.20 px (RAFT-large), and 1.03 px
  (RAFT-small, consistently below the geometric floor).
- **Experiment D (parameter sweeps, 960×540, ego-motion):**
  1. *Depth ratio* (`0.50, 0.30, 0.18, 0.10`): shelf tracks the ratio across all three estimators
     (RAFT-small `0.491, 0.300, 0.181, 0.100`; DIS `0.485, 0.299, 0.198, 0.142`; Farneback
     `0.416, 0.288, 0.185, 0.124`), and smaller boundary jumps (higher depth ratio) delay the
     crossing (e.g., RAFT-small 41.2 → 66.3 px; DIS 38.6 → 77.4 px; Farneback 27.3 → 49.1 px).
  2. *Hand box size* (`48.6` to `188.7 px`): larger boxes delay crossing while preserving the 0.18–0.20
     shelf; RAFT-small scales strongly with box width (20.1 → 108.7 px), DIS scales moderately
     (26.5 → 54.2 px), and Farneback saturates near its pyramid range (19.3 → 34.5 px).
  3. *Motion blur* (`0, 5, 11, 21 px` horizontal box kernel): degrades low-displacement gain
     (Farneback at 5.7 px: 1.00 → 0.84; RAFT-small: 0.98 → 0.94) while unexpectedly *delaying* the
     half-crossing (Farneback 29.3 → 34.7 px; DIS 41.0 → 49.8 px; RAFT-small 40.0 → 81.9 px at
     11 px blur, 67.1 px at 21 px) by suppressing high-frequency spatial aliasing; the 0.16–0.21
     shelf persists throughout.
  4. *Sensor noise* (`σ = 0, 5, 15, 30`): degrades low-displacement gain and shifts crossings earlier
     (RAFT-small 40.0 → 30.1 px, gain at 5.7 px 0.98 → 0.83; DIS 41.0 → 37.9 px; Farneback 29.3 →
     28.7 px), while the 0.18–0.20 shelf remains intact.

**Reverses if:** a defect is found in `scripts/measure_flow_gain_v2.py` or a rerun changes any metric
beyond numerical tolerance, in which case `results/flow_gain_v2.json` is regenerated and recorded
under a later entry.

## D080 — Paper v2: lead with silent background capture, integrate v2 experiments, state each limit once, and move housekeeping to Appendix A

2026-11-23. `paper/cyclegraph.tex` is revised in place as v2 (`paper-v2.0`); the deposited v1 file
remains preserved at tag `paper-v1.0` (D077). Nothing in `docs/PRE-REGISTRATION.md` changes.

- **Title.** *When Dense Optical Flow Measures the Background Instead of the Hand: Silent Object
  Switching Under Egocentric Camera Motion* (replacing the v1 "An Instrument Check..." title).
- **Framing and cuts.** Removed the confessional abstract ("this note makes no claim about...",
  "Not peer reviewed", essay retractions), cut Section 1 ("What this note does not show") and
  "Objections I expect", eliminated the word "note" throughout, replaced the vendor-drama opening
  with egocentric hand-speed measurement motivated concisely by occupational ergonomics, stated each
  caveat once in `\section{Limitations}`, and consolidated pre-registration status, pilot card,
  vendor context, and single-seed essay retractions in Appendix A.
- **New figures, tables, and literature.** Added a vector scene-geometry schematic (Figure 1),
  direct flow-field centerline profiles and 2D quiver panels at 68.0 px (Figure 2) with pixel-level
  capture and pipeline residual table (Table 1), four-estimator ego-motion vs static-camera
  comparison (Figure 3, Table 2), four-panel geometry/blur/noise sweep figure and table (Figure 4,
  Table 3), and verified primary-source citations for Brox & Malik (2011), Kroeger et al. (2016,
  DIS), and Xu et al. (2022, GMFlow).
- **Deferred work.** Real egocentric clip displacement validation (zero publishable clips locally;
  pilot values withheld under D018) and corpus-scale exposure measurement are specified cleanly in
  `docs/DESIGN-V2.md`.
- **Gates.** `scripts/export_paper_tables.py` generates all 5 vector figures, 7 tables, and macros;
  `tests/test_paper.py`, `tests/test_zenodo_metadata.py`, and `tests/test_flow_gain_v2.py` enforce
  zero bare measurements in prose, full PDF float/citation survival, and v2 artifact invariants.

**Reverses if:** any figure, table, or statement in `paper/cyclegraph.tex` is found wrong against
its artifact, in which case the artifact or paper is corrected under a later entry; `paper-v1.0`
remains untouched as the prior deposited version.

## D081 — Publication date follows first public reporting (2026-09-08), on the owner's instruction

2026-11-23. Following the owner's instruction recorded in lacuna's decision log, entry D114 ("blog
posts are the correct ones" for publication dates across the five deposits), this repository's
publication date is set to **2026-09-08**, the date the flow-gain essay was first published at
`https://caio.theodoro.dev/blog/cyclegraph-flow-is-not-hand-speed`.

- `CITATION.cff` `date-released` reads `2026-09-08`.
- `.zenodo.json` `publication_date` reads `2026-09-08`, `version` reads `paper-v2.0`, and `notes`
  records both dates ("First published on 8 September 2026 ... This version, paper-v2.0, is of 23
  November 2026.").
- `paper/cyclegraph.tex` prints `First version 8 September 2026; this version 23 November 2026` and
  notes both dates in the availability section.
- Nothing on Zenodo is modified by this commit; a future deposit uploads v2 as a new version under
  the concept DOI `10.5281/zenodo.24455089`.

**Reverses if:** the owner directs a different release date for the Zenodo deposit, in which case
`CITATION.cff`, `scripts/export_zenodo_metadata.py`, and `paper/cyclegraph.tex` are updated under a
later entry.

## D082 — Paper v2 deposited as a new Zenodo version; the deposit is not the registration clock

2026-11-23. The v2 PDF (`paper/cyclegraph.pdf`, md5 `f35054772c83bc0df5a9e979b39f9314`, built from `b96ad78`) is deposited as a new version of the Zenodo record that holds v1 (D077).

- **New record.** Record `24481779`, DOI `10.5281/zenodo.24481779`, created 2026-11-23 20:42 UTC, published the same day.
- **Concept DOI.** `10.5281/zenodo.24455089`, unchanged across versions.
- **Publication date on the record.** 2026-09-08, the date the flow-gain essay was first published (D081). The record date is the date of first public reporting, not the deposit date.
- **Deposit is not the registration clock.** The Zenodo timestamp records when the version was deposited (2026-11-23). It does not establish when the work was first made public or when its claims were fixed; that is the 2026-09-08 publication and the git history.
- **What cannot change.** The PDF file is fixed at deposit. The metadata (title, creators, description, keywords, related works, version) can be edited on later versions.
- **Known gap.** The `.zenodo.json` notes field did not persist as an additional description through the Zenodo form. The record carries the description and the version string but not the notes text; the notes remain in `.zenodo.json`.
- **Repo pointers.** `README.md` and `CITATION.cff` now name the v2 DOI. The v1 DOI `10.5281/zenodo.24455090` remains on its own record.

**Reverses if:** the owner withdraws the v2 deposit or directs a different publication date, in which case the record is edited (metadata only) and this entry is superseded by a later one.

## D083 — A factory-level interval is reported beside the registered one, post hoc; the registered interval is unchanged

> **2026-12-01, D087.** Coverage at 10 and at 5 factories is now measured (0.906 and 0.834 for the factory-level interval); see D087. The text below is as written.

2026-12-01. **Post hoc.** Nothing here was registered, no corpus record was read, and no
registered choice changes. `docs/PRE-REGISTRATION.md` is not edited and needs no amendment,
because the registered interval, its seed, its replicate count and H5's threshold are all as
they were.

**What was found.** The registered interval resamples `factory_id/worker_id` clusters, which
resamples workers and holds the set of factories fixed. H4 hypothesises that between-factory
variance exceeds between-worker variance. If H4 is true, the registered interval is an
interval for *these* factories and is read as one for the corpus. The simulation in
`scripts/measure_bootstrap_coverage.py` puts a number on that, on synthetic data with a known
mean and the corpus's shape (factory count as published, workers and observations per worker
as round stand-ins). `results/bootstrap_coverage.json`, 1,000 replicates, B = 1,000:

| Scenario (`factory_sd`, `worker_sd`) | worker-cluster (registered) | two-stage | factory-only |
|---|---|---|---|
| no factory effect (0, 1) | 0.957 | 0.994 | 0.946 |
| equal components (0.5, 0.5) | 0.491 | 0.947 | 0.936 |
| H4 true (1, 0.5) | 0.375 | 0.941 | 0.933 |

Each cell is the share of nominal-95% intervals that contained the true mean; the artifact
carries the Monte Carlo standard error of each (under 0.016) and the mean widths. Under the
H4 scenario the registered interval is about a quarter the width of the factory-level one.

**What changes.**

- `cyclegraph.estimation.bootstrap.factory_bootstrap_ci` resamples whole factories.
  `build_aggregate` computes it with the registered seed and replicate count and puts it on
  `StratumOutcome.factory_ci95_sensitivity`; `scripts/score_hal.py --aggregate` prints it
  beside the registered interval and labels it.
- It is **not** on `ExposureAggregate`, so no schema in `CONTRACTS.md` changes and the card
  cannot carry it. `design_effect` refuses it: H5 is decided on the registered interval.
- Factory-only was chosen over two-stage by the table: two-stage over-covers and is about
  40% wider when there is no factory effect, and is no better when there is one.
- The interval level is now a named constant (`CI_LEVEL`) and a test pins it. Before this,
  changing the percentiles to `[5, 95]` passed the whole suite under the name `ci95`.

**What it does not show.** The simulation is balanced, Gaussian and has no stratum
structure; real factories differ in size by an order of magnitude and the corpus is not a
random sample of factories. With 85 clusters the factory interval itself runs one to two
points under nominal. In a stratum with few factories it will be worse, and the function
refuses below two. The table says the registered interval can be far too narrow; it does not
say the factory-level one is right.

**Reading rule for the corpus run.** Both intervals are reported. The registered one decides
H5 and is the one the card carries. A reader generalising beyond the 85 factories should read
the factory-level one, and a write-up that quotes only the narrower interval without saying
which population it is for is the defect this entry exists to prevent.

**Reverses if:** the owner amends the pre-registration to make a factory-level or two-stage
interval primary, under a dated Amendments entry quoting the prior value, in which case this
sensitivity field becomes the registered one and the worker-level interval moves beside it;
or a coverage simulation with the corpus's actual factory sizes shows the factory-only
interval under-covering by more than five points, in which case it is replaced, not kept.

## D084 — Pilot-derived values are tracked in git; the tree is now gated against new ones and two sentences are corrected

> **2026-12-01, D087.** The gate did not read `.csv`, `.yaml` or `.yml` as this entry implies, and its scan missed `docs/METHOD.md`; see D087. The text below is as written.

2026-12-01. `README.md` said "No corpus frame, worker, factory or pilot value is in this
repository" and `docs/MODEL_CARD.md` said the project "releases no model". Both were true of
the two release trees, which `tests/test_release_leakage.py` holds, and false of the
repository, which is public. A scan of the tracked tree for the fields and figures that test
names finds them in the files `PILOT-VALUE-ALLOWLIST.txt` now lists: two result files with
pilot-derived operational rates, two pilot-derived figures quoted in `docs/RUBRIC.md` and in
this file (D072 already named both as leaks from the release), the same figure in a detector
script and its test, and one fitted probe, `results/probe_manipulation.joblib`. Rule 3 in
`AGENTS.md` reads "pilot values never leave `results/`"; a public repository's `results/` is
not a place values stay.

**Decision.**

- **Nothing is removed and history is not rewritten.** The values have been public since the
  commits that added them; deleting them from the tip would change what a reader sees and not
  what was disclosed, and rewriting history would break every hash this project cites. What
  they are is operational (decode rates, throughput, a box width, a frame count), not a duty
  cycle, an exposure value or anything at an identifiable unit, so D019's floor is not
  touched. Whether to remove them anyway is the owner's call.
- **No new pilot value enters a tracked file.** `scripts/validate.py` gains the
  `no-pilot-value-in-tracked-tree` gate, run by `make validate`. It fails on a tracked data
  file that gives a value to one of the release gate's pilot fields, on any tracked text that
  contains one of its pilot figures, and on any tracked model binary, unless the path is in
  `PILOT-VALUE-ALLOWLIST.txt` with a decision id that exists here. An allowance for a file
  that is gone, or that no longer trips the gate, is itself a failure, so the list can only
  shrink without a new entry. `tests/test_pilot_value_gate.py` shows the gate failing.
- **The two sentences are corrected** to say what is tracked and where it is listed.
- **`docs/BLOCKED.md` attributed 0.6933 to "the probe's own fidelity".** That is the sibling
  project's rung-1 probe (`docs/LINEAGE.md`). This repository's probe has its own figures in
  `results/probe_fidelity.json`. The line now says so.

**What the gate cannot see.** It matches seven field names, four figures and ten file
suffixes. A pilot value under a new field name, or typed into prose as a number it has not
been told about, passes. It is a tripwire for the known shapes, not a proof of absence, and
the two lists are the same lists the release gate uses so that extending one extends both
(`tests/test_pilot_value_gate.py` fails if they drift).

**Reverses if:** the owner decides the tracked values should not be public, in which case
the files are removed or redacted under a later entry and their allowlist lines go with them
(the gate forces that); or the withholding rule in D018 is relaxed for operational values,
in which case the gate narrows to exposure-bearing fields under that entry.

## D085 — The card's pilot verdicts regenerate from a tracked pass-or-fail ledger

2026-12-01. `MEASUREMENT_CARD.json` publishes five pilot verdicts whose source files are
under `results/pilot/`, which is withheld (D018). On any clone but the author's,
`scripts/refresh_card.py` therefore rebuilt those five as UNTESTED: the committed card could
not be regenerated from the committed tree, and nothing checked that it still matched.

**Decision.**

- `results/pilot_verdicts.json` records, for each pilot-gated claim that has a verdict, the
  status and nothing else. `cyclegraph.card.build` reads it when the pilot file is absent,
  refuses an entry with any key but `status`, refuses a status other than HOLDS or FAILED,
  refuses an id that is not pilot-gated, and raises when a pilot file is present and
  disagrees with the ledger.
- `scripts/refresh_card.py --check` rebuilds the card in memory and fails on any difference
  from the committed one other than the timestamp. `make validate` runs it.

**What the ledger is not.** It was copied from the status fields of the card as committed
at `7eccde8`, by a pass that did not have the pilot files. It makes the card *rebuildable*;
it does not make the pilot *auditable*, and it is one more place a verdict could be typed by
hand. It carries no hash of the withheld sources because none was available. No status
changed, and the committed card was not rewritten.

**Reverses if:** the owner supplies sha256 hashes of the withheld pilot files, in which case
they are added beside each status and the build checks them where the files are present; or
the pilot values are published under a later decision, in which case the ledger is deleted
and the card reads the files again.

## D086 — Post hoc: the sparse-tracking alternative measured, seed intervals added, and the reproduction path repaired

2026-12-01. **Post hoc**, all of it. The paper is not rebuilt and none of this is in it.
No published value in `results/flow_gain_seeds.json`, `results/flow_gain_v2.json` or any
other committed artifact changes; three files are added.

**1. The sparse arm.** The paper's third practical rule says to "prefer sparse keypoint
tracking or global-matching methods over box-median dense flow" near a third of the box
width. No sparse tracker had been run on the harness. `scripts/measure_flow_gain_sparse.py`
runs pyramidal Lucas-Kanade at two window and pyramid settings, each with and without a
forward-backward check, and a whole-box template match, over the same 20 seeds and nine
displacements as the published 960x540 Farneback arm, which it re-runs as its reference.
The decision rule was written into the script before the 20-seed run and is stored in the
artifact: every KLT arm below a mean gain of 0.5 at the 45.5 px point reads "collapses"; any
KLT arm at or above 0.9 through 68.0 px on at least 90% of seeds reads "candidate"; anything
else reads "mixed".

`results/flow_gain_sparse.json`, 20 seeds, mean gain (seeds at or above 0.9):

| Arm | 22.8 px | 34.2 px | 45.5 px | 68.0 px |
|---|---|---|---|---|
| Farneback (reference) | 0.881 (13) | 0.249 (0) | 0.211 (0) | 0.196 (0) |
| KLT 21 px, 4 levels | 0.997 (20) | 0.544 (5) | 0.257 (0) | 0.198 (0) |
| KLT 21 px, 4 levels, forward-backward | 1.001 (20) | 0.829 (16) | 0.574 (7) | 0.212 (0) |
| KLT 41 px, 5 levels | 0.951 (18) | 0.317 (0) | 0.205 (0) | 0.187 (0) |
| KLT 41 px, 5 levels, forward-backward | 1.000 (20) | 0.629 (11) | 0.292 (1) | 0.197 (0) |

**The label is "mixed"**, and what is under it is this:

- No KLT arm holds 0.9 through 68.0 px on any seed. By 68.0 px every arm is on the same
  shelf as dense flow, which is the background's motion.
- The forward-backward check moves the transition out by about one grid point and does not
  remove it. One arm of four stays above the 0.5 line at 45.5 px, which is why the label is
  not "collapses".
- **No arm abstained at any point on any seed.** The forward-backward check was the
  candidate guard: a point captured by the background should fail to track back. It did not
  fail. The points that survive past the knee are tracking the background consistently in
  both directions, so the tracker returns a confident, wrong vector, exactly as dense flow
  does. That is the paper's second rule again, for a guard it did not test.
- The larger window is worse, not better: a 41 px window on a 97 px box sees more
  background.
- The template arm is not evidence either way. Its gains past the knee run from under 1 to
  over 7 on single seeds; it is matching the wrong thing, and the reason is the renderer.

**What this cannot show.** The synthetic hand is a fixed window in image space whose texture
moves inside it (`src/cyclegraph/signal/synthetic.py`), not an object that travels and
occludes. A feature displaced past the window's edge has no correspondence in the second
frame, so at displacement d only the trailing part of the box is trackable at all, and an
honest tracker would have to abstain on the rest. On a real moving hand the features travel
with the hand. So this result is about sparse tracking *in this renderer*, and whether it
carries to video is exactly what `docs/DESIGN-V2.md` workstream B exists to find out. Four
KLT settings are not a tuning study, and no learned point tracker was run.

**What follows.** The paper's third rule is a recommendation without a measurement behind
it, and the one measurement now available does not support it as written.
`docs/RETRACTIONS.md` R4 records that. `paper/cyclegraph.tex` and the PDF are not edited:
there is no TeX toolchain on the machine that ran this, and the deposit is fixed (D082).

**2. Seed-bootstrap intervals.** The paper reports seed means, standard deviations and
ranges. `scripts/summarise_seed_intervals.py` resamples seeds from the committed per-seed
rows and writes `results/flow_gain_seed_intervals.json`. On the fine grid Farneback's mean
half-crossing is 28.2 px, 95% interval [27.1, 29.4] over 20 seeds; RAFT-small's on the
nine-point grid is 40.4 px, [39.4, 41.4] over 11. The intervals do not overlap. They are
intervals over textures on this renderer and carry no grid error: on the nine-point grid a
half-crossing is interpolated between points about 11 px apart, which the artifact says.

**3. The reproduction path.** Four defects, each found by running the documented command:

- `scripts/measure_flow_gain_seeds.py --raft-seeds 0`, the README's torch-free command,
  rewrote the artifact without its `raft` key, after which
  `scripts/export_paper_tables.py --check` died on a `KeyError`. The script now keeps the
  RAFT arm already on disk and says so.
- `constraints.txt` was named by `make lock` and never committed, and CI installed
  unconstrained. It is committed and CI installs under it. `.python-version` says 3.11.
- CI had no `pdftotext`, so the tests that read the committed PDF skipped on every run. CI
  installs it and fails on any skip.
- `docs/REPRODUCTION.md` said there was nothing to reproduce, that validation passes with
  `src/` empty, and gave an install line that fails at collection. Rewritten from commands
  that were run.

`requirements-flow.txt` pins the torch and torchvision with which RAFT-small reproduced two
committed seeds exactly; its header says how little that is. Model runtimes stay undeclared
(D022).

**One thing the re-run found.** On the machine that ran this, the Farneback reference
differs from the committed artifact in one value of 180 by one unit in the fourth decimal
(`farneback_reference` in `results/flow_gain_sparse.json`). So "regenerates exactly" is true
of the author's machine and "regenerates to the last stored digit" is what a third party
should expect. The sparse script holds its reference to that and records the difference.

**Reverses if:** an occluding-object renderer (`docs/DESIGN-V2.md` B) shows a sparse arm
holding gain where this one does not, in which case R4 is answered by that measurement and
this table is kept as the fixed-window result; or the paper is rebuilt, in which case the
third rule is rewritten there against whichever artifact then exists and this entry is cited
as the reason.

## D087 — Corrections to D083 and D084 after independent verification: the pilot gate reads the formats it lists, and the factory interval's small-stratum coverage is measured

2026-12-01. **Post hoc**, like the entries it corrects. An independent verification of the
D083 to D086 pass re-ran it from a fresh clone and found the gates narrower than their names.
Nothing registered changes, `docs/PRE-REGISTRATION.md` is not edited, no corpus record was
read, and no test was removed or loosened. D083 and D084 are left as written, with one dated
line under each pointing here.

**1. The pilot-value gate (corrects D084).** D084 said the gate matched "seven field names,
four figures and ten file suffixes". The model-binary suffixes worked. Of the five data
suffixes, three did nothing: `.csv`, `.yaml` and `.yml` were on the list and
were read with a pattern that needs a double-quoted key and a colon, so a CSV column or a
YAML key named `clips_probed` passed. In JSON the pattern also needed a bare number or a
container after the colon, so a quoted number or a `null` passed, and it matched a field name
only at the start of a key, so `n_clips_probed` passed. The verifier staged five leaks and
one tripped the gate.

What `scripts/validate.py` reads now, each with a case in `tests/test_pilot_value_gate.py`
that fails if the reader is removed:

- `.json`, `.jsonl`: a quoted key containing a pilot field name, followed by a colon, with
  any value.
- `.csv`, `.tsv`: a header cell containing a pilot field name with a non-empty cell under it
  in some row, or a row whose first cell is such a name with another non-empty cell. A header
  with no rows is a schema and passes.
- `.yaml`, `.yml`: a key containing a pilot field name at the start of a line, after a list
  marker, or inside a flow mapping, quoted or not. A pattern, not a YAML parser: the script
  runs before anything is installed.
- Any text file: the four figures as before, and three written variants of them, each
  anchored to its unit: the box width with its unit closed up, and the two throughputs as
  rounded for prose.

**What that scan found.** `docs/METHOD.md` E3 has carried the two pilot throughputs, rounded,
since D059. D084's scan looked for the unrounded figures and missed them, so
`PILOT-VALUE-ALLOWLIST.txt` was one file short and the README's "every such file is listed"
was not true. The file is now listed, against this entry. By D084's own rule nothing is
removed: the sentence has been public since the commit that added it, and whether it should
go is the owner's call. It is not in either release tree (`scripts/export_hf_dataset.py`
does not copy it), and `tests/test_release_leakage.py` is unchanged.

**What the gate still cannot see**, and `test_what_the_gate_is_known_to_miss` holds each of
these as a passing case so this paragraph cannot drift from the code:

- a pilot value under a field name that contains none of the seven (`probed_clips`);
- a figure rounded or formatted in a way nobody listed, including the throughput in a table
  cell with its unit in the column header, as D059's table has it;
- a pilot value in a format with no reader: TOML, plain text, a Markdown table, a Python
  literal, a notebook, a spreadsheet, an image;
- any pilot value that has no name and is not one of the listed figures.

It remains a tripwire for known shapes. "No pilot value is tracked beyond the allowlist" is
not something this gate can show, and no document should say it does.

**2. The factory-level interval in a small stratum (corrects D083).** D083 said the interval
"will be worse" with few factories and gave no figure, while `build_aggregate` computes it
for any stratum that clears D019's floor of five. `scripts/measure_bootstrap_coverage.py`
now repeats the H4 scenario at 10 and at 5 factories and writes the result to the
`few_factories` block of `results/bootstrap_coverage.json` (1,000 replicates, B = 1,000,
seed 777; coverage of a nominal 95% interval):

| Factories | worker-cluster (registered) | two-stage | factory-only |
|---|---|---|---|
| 85 (D083's row, regenerated identically) | 0.375 | 0.941 | 0.933 |
| 10 | 0.303 | 0.909 | 0.906 |
| 5 | 0.334 | 0.846 | 0.834 |

Monte Carlo standard error is at most 0.016 in any cell; the artifact carries each. The verifier's independent simulation, with its own bootstrap code, gave 0.913 and
0.818 for factory-only. So at the floor the factory-level interval is about twelve points
short of nominal: far closer than the registered one and still not a 95% interval. A
percentile interval over five resampled units cannot be; a t-interval on factory means would
be the usual remedy and is not implemented or tested here. `scripts/score_hal.py` now prints
the factory count and this caveat beside the interval. The simulation is still balanced; the
verifier's unequal-size run (2 to 111 workers per factory, 85 factories) gave 0.925 and is
not reproduced in this repository.

**3. Tests for wiring that had none.** Three mutants passed the suite and now fail it:

- `factory_ci95_sensitivity=None` in `build_aggregate`: `tests/test_aggregate.py` now
  asserts the field is present on an unsuppressed stratum, equals `factory_bootstrap_ci` on
  the same observations with the registered seed and replicate count, and is absent on a
  suppressed one.
- the `_carry_over_raft` call removed from `scripts/measure_flow_gain_seeds.py`'s `main`:
  `tests/test_seed_intervals.py` now runs `main` with a stubbed sweep and `--raft-seeds 0`
  and checks the arm on disk survives.
- a consistent edit of the card and the ledger together: `tests/test_card.py` now pins the
  five pilot statuses to the values the card carried when D085 copied them. This makes a
  silent edit loud. It does not make the statuses correct; only the withheld pilot files
  can, and D085's statement that the ledger is unaudited stands.

**Not done, and not claimed.** The line `scripts/score_hal.py --aggregate` prints is not
under test: the aggregate path needs a corpus that clears the floor and writes under
`results/`. The Amendments question D083 left to the owner is still the owner's. The
orientation documents (`AGENTS.md`, `docs/HANDOFF.md`, `docs/ARCHITECTURE.md`) now mention
D083 to D087.

**Reverses if:** the owner removes the tracked pilot-derived text, in which case the
allowlist lines go with it and the variants stay as tripwires; or a small-stratum interval
with measured coverage within three points of nominal at five factories is added, in which
case it replaces the factory-only percentile interval as the sensitivity interval under its
own entry, and this table is kept as the reason.

## D088 — Post hoc: the registered path is made runnable (seeded draw, H3/H4/H5 verdict files), a stdout count is removed, and H1a gets a null-labeller control

2026-12-02. **Post hoc.** Nothing registered changes and `docs/PRE-REGISTRATION.md` is not
edited. No corpus record, pilot record or frame was read; every input was synthetic. No
claim on the card changes status: `MEASUREMENT_CARD.json` regenerates identically.

**Why.** `docs/BLOCKED.md` says the main draw is blocked on money. It was also blocked on
code. Nothing in the tree drew the sample, `scripts/score_hal.py --aggregate` printed H4 and
the design effect and wrote neither, and H3's check was computed nowhere. A paid draw would
have left H3, H4 and H5 `UNTESTED` on the card (the defect D062 fixed for H2).

**1. The draw.** `src/cyclegraph/corpus/draw.py` and `scripts/draw_sample.py` draw the
registered N across factories, then workers within factory, then at random within a worker,
from a manifest and nothing else. The draw is seeded (777 by default, recorded), independent
of manifest order, and byte-identical when repeated (`tests/test_draw.py`). It checks D019 on
the drawn clips before anything is decoded and writes nothing for a draw that fails. The
record carries corpus-level counts, the drawn hours and the planned 4 Hz sample count, which
is the multiplier every per-frame rate in `docs/BLOCKED.md` needs.

**The allocation is an open owner decision, and the code does not make it.** "Stratified
over factories then workers within factory" names the strata and not how many clips each
receives. `equal` and `proportional` are both implemented for each stage, both are required
arguments, and neither is a default. H4's ratio and H5's design effect move with workers per
factory and clips per worker, so the rule has to be fixed in an entry here before a paid
draw, not chosen after one.

**2. The verdict files.** `src/cyclegraph/estimation/verdicts.py` holds the three registered
rules as written, and `score_hal.py --aggregate` writes `h3_plausibility.json`,
`h4_variance.json` and `h5_design_effect.json` where the card reads them. No estimator is
added. Three readings of the registration are built in and should be checked by the owner:

- H3 is `UNTESTED` until the duty-cycle control has a verdict ("this control runs before H3
  is reported"). A control that ran and failed does not block H3; its status is written
  beside H3's.
- H3 is `UNTESTED` when the frequency control is `FAILED` (the switch to spectral-primary).
  A frequency control that is itself `UNTESTED` does not block H3.
- H4 and H5 are `UNTESTED_ARM_B` at 200 clips. At 40,000, an H4 whose denominator was never
  measured is `UNTESTED` (D053, D064).

Each file carries workers per factory and clips per worker and no HAL value; the values stay
in the aggregate record that `--aggregate` already wrote.

**3. Only a registered size is the corpus.** `--aggregate` now refuses a manifest that
clears the floor but is neither 200 nor 40,000 clips. Before this, a five-factory pilot or a
partial draw would have been written as the aggregate record under the stratum name
`corpus`. A manifest below the floor is still printed as suppressed, as before.

**4. A count on stdout.** `scripts/estimate_frequency.py` printed how many resolved peaks
sat below 0.05 Hz, over the pilot factory's clips. That is a per-factory number in a log,
where D018 allows pass or fail. The line now states the caveat about H2b and prints no
figure. The per-clip values are unchanged in the gitignored output.

**5. H1a null-labeller control.** `scripts/measure_h1a_null.py` writes
`results/h1a_null_control.json`: 30 simulated clips of 750 instants, 2,000 draws under each
of five seeds, three simulated labellers against a simulated judge, scored with
`H1A_LABEL_SOURCE_MAD`. A sample of draws is passed through `exposure.duty.agreement` and
the script fails if the two verdicts differ. Share of draws in which H1a holds (mean over
seeds; the artifact carries the spread):

| Mean duty | Between-clip SD | Constant yes | Clip-blind base rate | 90% accurate |
|---|---|---|---|---|
| 0.5 | 0.03 | 0.000 | 1.000 | 1.000 |
| 0.5 | 0.12 | 0.000 | 0.000 | 1.000 |
| 0.9 | 0.03 | 0.000 | 1.000 | 0.008 |
| 0.9 | 0.06 | 0.000 | 0.682 | 0.019 |
| 0.9 | 0.12 | 0.000 | 0.010 | 0.038 |

Reading. H1a's statistic measures bias in the duty cycle and the spread between clips. When
clips differ little, a labeller that knows nothing about any clip passes it. At a high duty
cycle, a labeller that is right at 90% of instants fails it, because symmetric errors pull
its duty cycle toward one half; that failure is a real bias and the gate is right to report
it. So a pass does not show the labeller sees the clip, and H1a's outcome alone selects
between 200 and 40,000 clips.

Limits. The clip-blind labeller is handed the true base rate. Both error models are
symmetric and independent across instants, and the judge's accuracy of 0.97 is a choice.
This is evidence about the rule and not about the probe, the judge or the pilot.

**Left to the owner, not decided here.**

- The allocation rule for both stages (item 1).
- Whether H1a's report must show a base-rate comparator on the same clips (a labeller with
  shuffled clip assignments), so that a pass can be told from a clip-blind pass. Adding it
  would change what H1a's report contains and needs its own entry.
- `docs/BLOCKED.md` prices Arm A from a one-factory clip length. The draw record now gives
  the sample count for any draw, so the price can be recomputed from the whole-corpus
  manifest once it exists. `docs/BLOCKED.md` is not edited here.

**Not done, and not claimed.** No registered claim is resolved. The path was run end to end
only on synthetic inputs, at Arm B's size (`tests/test_registered_path.py`). Arm A's verdict
wiring is tested at 400 clips with the registered sizes patched in the test; the aggregate
has not been run at 40,000 clips. The draw has not been run on the real manifest, which does
not exist in the tree. `score_hal.py` still prints clip counts in its H2c lines on the pilot.

**Reverses if:** the owner fixes an allocation, in which case it becomes the only accepted
value and the other is removed; or the owner reads "runs before H3 is reported" as requiring
the control to hold, in which case H3 is `UNTESTED` under a failed control and
`tests/test_registered_path.py` changes with it; or the owner decides a floor-clearing draw
of another size may be aggregated, in which case it needs a stratum name of its own in
`CONTRACTS.md` and item 3's refusal is narrowed to that name.

## D089 — Post hoc: a registered manifest is not a registered measurement; refusals print no count; the arm is gated on H1a; and a draft re-pricing of the main draw

2026-12-02. **Post hoc.** Nothing registered changes and `docs/PRE-REGISTRATION.md` is not
edited. No corpus record, pilot record or frame was read; every input was synthetic. No
claim on the card changes status: `MEASUREMENT_CARD.json` regenerates identically.

**Why.** A review of D088 found that two of its statements were not true of the code, and
that three readings it built in were looser than the registration. This entry corrects them.
D088's text stands as written; where the two differ, this entry is the one in force.

**1. D088 item 3 was wrong: a partial run could be written as the corpus.** The refusal
tested the number of clips in the manifest. It did not test how many of them the speed stage
had reached, and a clip with no speed record was skipped without a word. A 200-clip draw
whose speed stage stopped partway cleared the floor and was written as the aggregate under
the stratum `corpus`, with H3 beside it. "The analysis stops at the pre-registered N" is not
met by that. `scripts/score_hal.py --aggregate` now refuses, exits 2 and writes nothing when
any clip of the draw has no speed record or has the status `no_detector`.

A clip the stage attempted and could not score (`low_coverage`, `flow_failed` and the like)
counts toward N and is absent from the aggregate. It is not imputed (rule 4). Every verdict
file now carries `clips_drawn` and `clips_aggregated`, so the gap is on the record. These
are corpus-level counts of a draw that cleared the floor.

**2. D088 item 4 and the draw's docstring were wrong: a refusal printed a count.**
`stratified_draw` checked that the manifest held enough eligible clips before the D019 check
could run, and its message carried the eligible count. On a one-factory manifest that is a
per-factory figure on stderr. The message, and the one in `allocate`, now carry no count.
`scripts/draw_sample.py`'s docstring says what the code does. The H2c line in
`score_hal.py` that D088 named and left no longer prints clip counts for a partial pilot.

**3. The arm is chosen by H1a, and the code now checks it.** D088 inferred the arm from the
clip count. The registration says the arm is "chosen by H1a on the pilot and by nothing
else". `--aggregate` now reads H1a's pilot status where the card reads it, and refuses
unless it is `HOLDS` for a 40,000-clip manifest or `FAILED` for a 200-clip one. It also
refuses when the label store's source is not the arm's (probe for A, judge for B). H1a is
`UNTESTED` today, so no registered-size manifest can be aggregated until it has a verdict.
That is intended.

**4. H3 and the switch to spectral-primary.** The registration names two triggers and D088
checked one. H3 is now `UNTESTED` when H2c is `FAILED` on the pilot, as well as when the
frequency control is. The pilot's detector-coverage trigger is not a verdict file and is not
checked; it is left to the owner below.

**5. H3 under a failed duty-cycle control. This replaces D088's reading.** D088 reported
H3's own status beside a failed control. The registration says that if the control fails
"H3's plausibility would be meaningless". H3 is now `UNTESTED` under a failed control, with
the control's status written beside it. This is the reversal D088's own clause named, taken
as the conservative default until the owner signs either reading.

**6. A value that was not measured is not a falsification.** A NaN median made H3 `FAILED`
and a NaN design effect made H5 `FAILED`. Both are now `UNTESTED`.

**7. Arm B prints no H4 or H5 value.** At 200 clips both are `UNTESTED_ARM_B`. The script
still printed an H4 line with `HOLDS` on it, and the design effect, above them. The H4 line
is removed and the design effect is printed under Arm A only.

**8. A registered draw's stage records are refused in the pilot's directory**, so a main
draw cannot overwrite the pilot's gate files.

**9. A test D088 lacked.** Removing the clip-share bound from the draw's floor check left
every test passing. `tests/test_draw.py` now has a draw that fails on that bound alone.

**10. Draft, for the owner to sign: the main draw re-priced.** `docs/BLOCKED.md` priced Arm
A by multiplying 40,000 clips by one factory's clip length. That is more video than the
corpus holds, and it is a figure derived from the pilot in a tracked file. The main-draw
section is rewritten on the published totals (10,000 hours, 192,903 clips, hence the ~187 s
and ~750 samples of D018), with the same per-frame rates, each dollar line naming its rate.
The figures and their arithmetic are in `docs/BLOCKED.md` and are not repeated here. They
are estimates. They are a draft until the owner signs this item; the edit is one hunk and
reverts cleanly. `docs/DESIGN-V2.md` now points at that section and quotes no price.

**Left to the owner, not decided here.**

- Whether item 5's reading or D088's is the registered one.
- Whether a draw with many attempted-and-unscored clips needs a completeness threshold
  before it is aggregated. None is registered and none is invented here.
- How the pilot's detector-coverage trigger (item 4) is recorded so the code can read it.
- Item 10's price.
- D088's open items (the allocation rule, the H1a comparator) are unchanged.

**Not done, and not claimed.** No registered claim is resolved. Everything was run on
synthetic inputs only (`tests/test_registered_path.py`, `tests/test_draw.py`). The aggregate
has still not been run at 40,000 clips, and the draw has not been run on the real manifest,
which does not exist in the tree. The price in item 10 has not been checked against a draw
record, for the same reason.

**Reverses if:** the owner reads the duty-cycle control as informative and not gating, in
which case item 5 returns to D088's reading and the test changes with it; or the owner
registers a completeness threshold, in which case item 1's refusal is widened to it; or the
owner rejects item 10, in which case that hunk of `docs/BLOCKED.md` is reverted and the
prior text stands with its defect recorded here; or H1a's verdict is moved off the pilot's
ledger, in which case item 3 reads it from wherever the card does.

## D090 — Post hoc protocol, fixed before any frame is decoded: an instrument check on public EPIC-KITCHENS-100 video, and a single-plane and texture control for the gain sweep

2026-12-02. **Post hoc and unregistered.** `docs/PRE-REGISTRATION.md` is not edited and no
claim on the card can change status from anything below. This entry is the protocol. It is
committed before any EPIC-KITCHENS video is downloaded or decoded and before any detection
value is read; the results, and every deviation from this text, go in D091. At the time of
writing one detection file had been opened to read its container type and frame count, and
the public video-information table had been read for durations and frame rates. Nothing
else.

**Why.** Two findings from outside review stand against the published instrument work
(`paper/cyclegraph.tex`, `results/flow_gain_seeds.json`). First, no real frame is in any
public evaluation, so nothing shows whether real egocentric hand motion reaches the
displacements at which the synthetic gain collapses. Second, a reviewer found that Farneback
gain also collapses on a scene with one plane and no depth discontinuity, which the paper's
mechanism sentence ("smoothed across the depth discontinuity") does not survive, and the
tree has no such control. Both can be measured for nothing on public data and synthetic
renders.

**What this is not.** It is not the registered frequency control (NC-f). That control is a
factory minus EPIC gap in speed-path HAL and needs the factory side, which does not exist.
No HAL, no duty cycle, no `HandSpeedEstimate` and no speed in mm/s is computed on EPIC here,
so the EPIC side of NC-f is not produced. It is not a statement about factory work, about
`builddotai/Egocentric-10K`, or about occupational exposure. Kitchens are a convenience
sample of real egocentric hand video and are used only to ask what the instrument does on
real frames. NC-f stays `UNTESTED`.

**Access, corrected.** `docs/BLOCKED.md` and `docs/METHOD.md` say EPIC-KITCHENS-100 needs an
institutional email address. On 2026-12-02 the University of Bristol repository served the
videos (DOI 10.5523/bris.2g1n6qdydwa9u22shpxqzp0t8m) and the automatic hand-object
detections (DOI 10.5523/bris.3l8eci2oqgst92n14w2yqi5ytu) over plain HTTP with no login.
The licence shown there is the Non-Commercial Government Licence; the annotations
repository states CC BY-NC 4.0. This use is non-commercial research. No frame, crop, mask
or per-frame record is committed or redistributed; only pooled numbers are.

**Sample.** From `EPIC_100_video_info.csv` at annotations commit `ea8b4045`: videos at
1920x1080 with duration from 60 s to 200 s, excluding the two whose hosted detections the
maintainers say are wrong (P01_109, P27_103). Participants are sorted and permuted with
`numpy.random.default_rng(20261202)`; the first eight are taken, and for each one eligible
video is drawn with the same generator. If a file cannot be fetched the next participant in
the permutation replaces it and the replacement is recorded. Eight videos is the budget: the
host measured under 1 MB/s here. The draw is written to disk before any video is fetched.

**Hand reference.** The hosted detections (Shan et al. 2020 detector, run by the dataset
authors). Per frame and per side, the highest-scoring hand with score at least 0.5, the
threshold the maintainers recommend. Boxes are scaled to a 960x540 frame, the decode size
the registered path uses. This reference is a detector, not a manual track, and its jitter
enters every displacement.

**M1, the displacement distribution.** For every frame and side present at frames t and
t+2, the box-centre displacement, rescaled linearly to one thirtieth of a second (the
corpus's frame interval). Reported pooled: quantiles; the share of pairs at or above 22.8,
34.2 and 45.5 px (the synthetic grid points either side of the collapse at 960x540 in
`results/flow_gain_seeds.json`); the same as a fraction of the box width (0.236 and 0.354,
the synthetic ratios); the median box width. Detector jitter is estimated per video by
moments from lags 1 and 2 (2σ² = (4·E[d1²] − E[d2²])/3), reported as a sensitivity and not
subtracted. Interval: percentile bootstrap resampling videos, B = 10,000, seed 777. With
eight clusters that interval under-covers (`results/bootstrap_coverage.json` gives 0.83 at
five clusters for a different statistic) and is printed with that sentence. Reading, fixed
now: the share at or above 22.8 px is "common" at 5% or more, "occasional" from 1% to 5%,
"rare" below 1%.

**M2, flow on real pairs.** Frames decoded to grey 960x540. Start frames are those where
one side is present at t..t+8. Two strata per video: 200 start frames taken systematically
in time, and the 100 with the largest lag-2 reference displacement, at least nine frames
apart, excluding any whose box width changes by more than a factor 1.5 across the window.
For each start frame and lag L in {1, 2, 4, 8}, Farneback with the repository's parameters
gives the direct field t to t+L. Two references: the detector's centre displacement over L,
and the chain, the vector sum over the L lag-1 steps of the component-wise median flow in
that step's box. Two ratios: median flow magnitude in the box at t over the detector
reference, and the magnitude of the median direct vector over the chain reference. Each
ratio is binned by the *other* reference, because binning a ratio by its own noisy
denominator manufactures a fall. Bins are the synthetic grid: under 5.7, 5.7 to 22.8 (the
plateau), 22.8 to 34.2, 34.2 to 45.5, 45.5 and over. A bin needs 30 pairs from at least
three videos or it is `UNTESTED`.

Reading, fixed now, for each ratio: the collapse is **reproduced** on real frames if the
median ratio at 45.5 px and over is below half the plateau median; **not reproduced** if it
is above 0.8 of it; **inconclusive** between. Motion blur grows with displacement in real
video and no arm here separates it from search range, so "reproduced" would say Farneback
under-reports large real displacements and would not say why.

**M2 control.** The same box mirrored left to right, kept only where it overlaps no hand
detection of any score at t or t+L. If the Spearman correlation between flow magnitude and
the detector reference is as high in the mirrored box as in the hand box (difference under
0.1), the hand-box statistic is following the camera and M2 is read as uninformative.

**M3, real frames as texture.** Three frames per video (at one quarter, one half and three
quarters of its length) replace the synthetic texture in the 960x540 gain sweep on the
published nine translations, with two planes and with one. Reading: the synthetic texture is
representative if the median half-crossing over real textures lies inside the 20-seed
synthetic range on the same grid.

**M4, single plane and texture families, synthetic.** Farneback at 960x540, seeds 0 to 19,
nine translations, with the background at the published 2.5 m and at the hand's 0.45 m, for
four textures: the published three octaves, a finer and a coarser set of octaves, and
1/f-filtered noise. This arm was prompted by a reviewer's result on seven seeds, so it is
confirmatory of something already seen and is labelled so. Reading: if single-plane gain is
below 0.5 at 45.5 px on the published texture, the paper's depth-discontinuity sentence is
retracted for Farneback in `docs/RETRACTIONS.md`.

**Privacy.** EPIC participants are people filmed at home. Results are pooled over videos.
No number is reported for one participant or one video; the spread across videos is given
as a minimum and maximum with no label. The videos used are named in the provenance block
with their hashes, because a measurement whose inputs cannot be named cannot be repeated.
Per-pair records stay untracked.

**Reverses if:** the owner judges that reading pixel displacement on EPIC before NC-f runs
compromises that control, in which case the eight videos drawn here are excluded from the
NC-f draw (the draw file names them) and this entry and D091 are marked withdrawn.

## D091 — Post hoc results of D090: what eight public kitchen videos and a one-plane control say about the flow instrument, and every deviation

**Date:** 2026-12-02. **Status:** post hoc, instrument only. Nothing registered changes. The
registered frequency control NC-f was not run and stays `UNTESTED`; no HAL, duty cycle or
speed in mm/s was computed on EPIC video, and nothing here is a statement about factory
work, about the corpus, or about occupational exposure. Eight people in their kitchens are
a convenience sample.

Every number below is in `results/epic_instrument.json` (M1 to M3) or
`results/flow_gain_controls.json` (M4); the readings are D090's rules applied by
`scripts/measure_epic_instrument.py` and `src/cyclegraph/signal/realframes.py`, and
`tests/test_realframes.py` recomputes them from the artifact's own numbers.

**M1, how far hands move.** Over 87,287 frame pairs in eight videos, the median box-centre
displacement per 1/30 s at 960x540 is 4.7 px, the 95th percentile 24.2 px and the 99th
44.7 px. The share at or above 22.8 px, where the synthetic gain starts to fall, is 5.6%
(video bootstrap 4.0% to 7.0%, which under-covers at eight clusters); at or above 45.5 px
it is 1.0%. D090's rule reads 5.6% as "common", and the interval crosses the 5% line, so
the word is the rule's and the evidence is "at the boundary between occasional and common".
The detector's own jitter is not small: the median per-video standard deviation is 7.0 px,
and moving the threshold up by three jitter standard deviations of a difference leaves
0.6%. So the round-0 question, whether real hand motion reaches the band where the
synthetic sweep collapses, has the answer: yes in these videos, in a few percent of
instants, with the lower end of that range not distinguishable from detector noise.

**M2, does Farneback under-report the larger real displacements.** By D090's rule, pooled
over lags, both ratios read "reproduced": flow magnitude over the detector reference falls
from 0.40 on the plateau bin to 0.15 at 45.5 px and over, and the direct vector over the
chained reference falls from 0.99 to 0.37. The mirrored-box control reads "informative" by
a hair: Spearman 0.41 in the hand box against 0.30 in the mirrored one, a difference of
0.106 against a threshold of 0.1. Three things make this weaker than the word:

- The plateau of the detector ratio is 0.40 and not near 1. Median flow in a detector box
  is well under the box centre's displacement even where nothing is expected to fail, so
  that ratio is not a gain in the sweep's sense.
- At lag 1 the chained reference is the direct estimate, so the chain ratio is a test only
  at lags 2, 4 and 8. Split by lag (added at analysis, below), it reads "not reproduced"
  at lag 2, with a ratio of 0.99 on 127 pairs at 45.5 px and over; "inconclusive" at
  lag 4; and "reproduced" at lag 8. Lag 2 is 1/30 s, the interval the pipeline uses. A
  direct estimate that agrees with its chain can mean both follow the hand or both follow
  what is behind it; the detector ratio, which could tell these apart, is `UNTESTED` at
  lag 2 for lack of pairs in the upper bins.
- Lag 8 reaches large displacements by skipping frames, which changes blur, pose and
  appearance together. D090 named the confound; the by-lag split shows the pooled reading
  rests on it.

So the under-report is seen on real frames where frames are skipped and is **not shown at
the pipeline's own interval**. That is the result, and it is not a confirmation of the
paper's synthetic collapse on real video.

**M3, real frames as texture.** D090's rule reads "representative": the median two-plane
half-crossing over real textures is 26.2 px against a synthetic range of 26.1 to 32.4 px.
The rule assumed curves that start near 1. On real frames 10 of 24 two-plane curves are
already below one half at the smallest displacement and have no crossing, the median is
over the 14 that do, and the median gain at 5.7 px is 0.71. With one plane the median
gain is 0.90 at 5.7 px and 0.30 at 45.5 px. The honest reading: on real kitchen frames the
synthetic sweep's clean plateau does not exist with two planes, the collapse by 45.5 px
does, and "representative" overstates the agreement.

**M4, one plane and four textures.** With the background at the hand's distance, mean gain
at 45.5 px on the published texture is 0.25 and 20 of 20 seeds are below one half. D090's
retraction rule fires and `docs/RETRACTIONS.md` R5 is that retraction. On the coarser
octave texture 14 of 20 one-plane seeds are below one half at 45.5 px and on 1/f noise 19
of 20, so the one-plane collapse point depends on texture more than the two-plane one.

**Deviations from D090, all of them.**

1. Seven of the eight videos are in the dataset's 2018 deposit and not in the extension
   deposit D090 named; both are in the artifact's provenance block. No replacement was drawn.
2. Fetching used eight ranged connections per file and was several times faster than the
   single-connection rate D090 quoted.
3. Frames are decoded at a constant 60 or 50 a second, the rate the dataset's frames were
   extracted at. The first decode kept the container's timestamps and drifted against the
   detection index by about one frame in a thousand. This was found by an alignment check
   after one video had been measured, and that video's pooled control correlations had been
   looked at; the run was discarded and all eight were measured again. The check now runs
   inside the measurement: of 24 stretches, 22 have the boxes best aligned at offset 0 and
   24 within one frame. Decoded frame counts are 4 to 6 short of the detection counts, at
   the end of each video.
4. M1 rescales by the extraction rate, 60 or 50, not the container's 59.94.
5. The box-width exclusion is applied to every window start, a start chosen by both
   strata is kept once, and the nine-frame gap in the "largest" stratum holds across both
   hands.
6. The draw picks one video for every participant in permuted order up front; the first
   eight are what D090's wording gives.
7. Added at analysis, none of it in D090: a video bootstrap on bin medians (B = 2,000);
   the jitter sensitivity as a share above a raised threshold; pair counts by lag and
   stratum; the by-lag split of M2; the caveat on M3's reading. The by-lag split was added
   after the pooled result was seen and changes how it is read, against the result's
   favour.
8. Texture frames are at one quarter, one half and three quarters of the detection count.
9. After D090 was committed and before the draw, two frames of one detection file outside
   the sample were printed to confirm the wire format.
10. M4: one of 180 gains in the published arm regenerates one unit in the fourth decimal
    from `results/flow_gain_seeds.json`, as D086 saw; the library versions were stamped into
    the M4 file after the run from the same interpreter, and the script now writes them.
11. `docs/BLOCKED.md` and `docs/METHOD.md` say EPIC-KITCHENS-100 needs an institutional
    email address. The videos and detections used here were fetched from the public
    deposits with no account. Those sentences are not edited; whether NC-f is thereby
    unblocked is the owner's call, because it also needs the factory side, which is blocked
    on cost.

**Effort, observed.** 3.75 GB downloaded in 761 s; 4,490 CPU-s for the eight measured
videos and 246 CPU-s for the texture sweeps (`results/epic_instrument.json`, `effort`); the
M4 sweep printed 927 CPU-s. No GPU, no model call, no label, $0. A discarded first pass
under the wrong decode cost roughly a further 2,000 CPU-s, estimated from one completed
video and three killed ones.

**Reverses if:** the owner judges that these eight videos compromise NC-f (D090's clause,
unchanged); or a manual hand track on any of these videos shows the detector's box centre
is wrong by more than the jitter figure above, in which case M1 and the detector ratio
are withdrawn; or a rerun on another OpenCV build moves any reading across its rule's line,
in which case both builds are printed.

## D092 — Post hoc protocol, fixed before any frame is decoded: the control side of the frequency control on public EPIC-KITCHENS-100 video, the three missing verdict producers, and two refusals on the aggregate path

2026-12-03. **Post hoc and unregistered.** `docs/PRE-REGISTRATION.md` is not edited. This
entry is the protocol. It is committed and pushed before any video for it is downloaded or
decoded; results and every deviation go in D093. What had been read when this was written:
D091's pooled artifact and the 28-video seeded order in the untracked
`results/epic_instrument/draw.json` (identifiers, durations and frame rates only). The eight
videos of D091 are among the 28, and D091's displacement and flow-ratio readings on them are
known. No HAL, duty cycle, label or speed in mm/s has been computed on any EPIC frame.

**Why.** Outside review (round-3 score, deficits 1 and 3) found that no registered claim has
moved since the pilot, that `results/pilot/h1a.json`, `results/nc_duty_cycle.json` and
`results/nc_frequency.json` have readers and no writer, that `scripts/score_hal.py
--aggregate` writes a `corpus` aggregate when part of a registered draw has no labels, and
that no verdict records the draw it came from. `docs/BLOCKED.md` says EPIC-KITCHENS needs an
institutional email; D091 showed the videos and hosted hand detections download with no
login. The control side of NC-f can therefore be measured for nothing. The factory side
cannot: the corpus is gated and no token is on this machine (P4 records the evidence).

**What this is not.** It is not a verdict on NC-f, NC-dc or H1a. NC-f is a factory minus
EPIC gap and the factory side does not exist; all three stay `UNTESTED` on the card, in
those words. Nothing here is an occupational exposure. A HAL figure computed on kitchen
video is a reading of the instrument on a control corpus and is labelled "control side"
wherever it appears. The registration names no EPIC sample, so whether these 28 videos are
*the* control side of NC-f is the owner's ruling; until then the record written below says
`control_side_registered: false`.

**P1. Producers (code, with tests, no model).**
- `scripts/judge_negative_control.py` writes `results/nc_frequency.json` and
  `results/nc_duty_cycle.json` from a factory-side `ExposureAggregate` and a control-side
  record, by the registered rules only: NC-f `HOLDS` iff factory median HAL minus control
  median HAL on the speed path is at least 0.5; NC-dc `HOLDS` iff the duty-cycle gap is at
  least 0.25 and the HAL gap at least 1.0. A missing side, a side that is not a registered
  draw, a control record whose `mapping` is not `akkas-2015-speed-dc`, or mixed label sources
  is `UNTESTED` with the reason, never a verdict. The rule functions live in
  `src/cyclegraph/estimation/controls.py`.
- `scripts/compare_label_sources.py` writes `results/pilot/h1a.json`: mean absolute
  difference of duty cycle over clips both sources scored `ok`, against 0.05, refusing a
  partial pilot the way `compare_rates.py` does, and refusing two files with one
  `label_source`.
- `scripts/score_control.py` scores a public control corpus through the same library
  functions the factory path uses (`speed_sample`, `hand_speed_estimate`,
  `duty_cycle_estimate`, `score_speed_path`), and is what P3 runs.

**P2. Two refusals on the aggregate path.** `score_hal.py --aggregate` refuses unless every
drawn clip has a label row at every sampled instant (N1), and reads the draw record beside
the manifest: it refuses a draw whose seed is not the registered seed or whose manifest hash
does not match, and writes the seed and both hashes on each verdict record (K2).

**P3. Control-side measurement on EPIC-KITCHENS-100.**

*Sample.* All 28 videos of the D090 seeded order (seed 20261202, one video per participant,
60 to 200 s, 1920x1080). No other video is opened. Each video is one clip. A video that
cannot be fetched or whose sha256 differs from D091's fetch record (for the eight that have
one) is reported missing and not replaced.

*Pipeline, as registered and as `scripts/build_signal.py` runs it.* 4 Hz instants; frames
decoded to 960x540 grey at the dataset's extraction rate (D091 deviation 3); pair
(t, t + 1/fps_clip); Farneback at the tracked defaults; hand boxes from the hosted
detections with score at least 0.5, `mask_source: "100doh"` (the hosted files are that
detector's output); ego-motion as the mask-complement median; 85 mm hand breadth;
`akkas-2015-speed-dc`. Labels from the tracked head `results/probe_manipulation.joblib` over
frozen `facebook/dinov2-small`, `label_source: "probe"`, the Arm A labeller. The hand-count
head is the sibling project's and is not on this machine, so no label can be nulled by a
head conflict; that is a deviation from `run_labeller.py` stated here in advance.

*Readings, each fixed now.*
- **C1, control-side level.** The median over clips of speed-path HAL, with a percentile
  interval from resampling participants (B = 10,000, seed 777; 28 clusters at most).
  Reported with the count of clips by status. Derived and stated as arithmetic, not a
  verdict: NC-f can hold only if the factory median is at least C1 + 0.5. **Joint reading
  with H3:** if C1 + 0.5 is above 6.2, the upper edge of H3's window, the registered design
  cannot pass both NC-f and H3 with this control side, reading `not jointly satisfiable`;
  otherwise `jointly satisfiable`, with the width of the remaining window printed.
- **C2, the H2c bounds on the control.** Aggregate box coverage against 60% and flow-null
  rate against 10%, over all instants. Reading `operable` iff both clear.
- **C3, discrimination inside the control corpus, against labels this project did not
  make.** EPIC's narration segments (annotations repository at the commit D090 pinned,
  train and validation files) carry a verb class. Repetitive set, fixed here from the class
  names alone: `wash, cut, mix, dry, shake, scrape, scrub, peel, knead, rub, brush, grate,
  sharpen, crush, pat, sprinkle`. Every other annotated segment is the comparison set; an
  instant inside segments of both sets is dropped. Per video and per set: RMS residual
  speed in mm/s over measured instants, probe duty cycle over labelled instants, and HAL by
  `akkas-2015-speed-dc`. A video enters only with at least 40 measured instants in each
  set. Statistic: the paired difference, repetitive minus other. Reading `discriminates`
  iff at least 6 videos enter, the median paired HAL difference is at least 0.5 (the
  registered NC-f gap), and the exact one-sided sign test on HAL differences has p at most
  0.025 (Holm over the two tests in this family: HAL and speed alone). `does not
  discriminate` iff at least 6 enter and either condition fails. `UNTESTED` under 6. The
  same paired difference is printed for ego-motion magnitude, so a reader can see whether
  the head moved differently too.
- **C4, a second label source on the same clips (H1a's statistic, not H1a).** Duty cycle
  from the probe against duty cycle from the hosted detector's contact state (any hand with
  score at least 0.5 in contact with a portable or stationary object counts as
  manipulating; an instant with no detection row is unscored). Mean absolute difference
  over clips both score `ok`, against 0.05, with the participant-resampled interval. The
  contact state is not the registered judge and "in contact" is not "manipulating", so this
  cannot decide H1a in either direction; it is what the H1a producer returns on real video
  with two free sources. Reading `agree` or `disagree` by the 0.05 line.
- **Sensitivity, printed beside C1 and not a reading:** C1 with the pair at t + 2/fps_clip
  (about 1/30 s, the factory corpus's interval), and C1 at 79.5 and 90.4 mm hand breadth.

*Privacy and licence.* EPIC-KITCHENS-100 is released for non-commercial research. Nothing
is redistributed: no frame, crop, feature, label row or per-video number is tracked. The
tracked artifact `results/epic_control_side.json` is pooled over participants and names no
video or participant except through the public draw's hash. Per-clip records stay under the
untracked `results/epic_control/`.

**P4. Access evidence.** `scripts/probe_access.py` requests one file of the gated corpus
with no token, the Ego4D licence endpoint, and one EPIC video header, and writes the status
codes with a timestamp to `results/access_probe.json`. `docs/BLOCKED.md` is corrected from
it.

**Budget and stopping.** One pass over 28 videos; no rerun with other parameters after a
reading is seen, except a rerun forced by a defect, which D093 lists with what was seen
before it. Estimated before running: 13 GB fetched, under 3 CPU-hours.

**Reverses if:** the owner rules that measuring a control side before the factory side
compromises NC-f, in which case `results/epic_control_side.json` is withdrawn and the
producers stay; or a hand-labelled sample shows the probe's duty cycle on kitchen frames is
wrong by more than 0.25, in which case C1, C3 and C4 are withdrawn as readings of the
labeller rather than of the clips.

## D093 — Post hoc results under D092: the control side reads low and outside the fitted range, the instrument does not separate repetitive from other kitchen activity, two free label sources disagree, and the producers and refusals exist

2026-12-03. **Post hoc and unregistered.** D092 fixed the protocol in commit `159ab00`
before any frame was decoded. This entry is the results and every deviation. No registered
claim changes status: `scripts/refresh_card.py --check` reproduces the committed card, and
NC-f, NC-dc and H1a stay `UNTESTED`.

**Why.** D092 says why the work was done. This entry exists because a protocol with no
results entry is a promise, and because two of the four readings went against the
instrument and belong where a reader of the decisions will find them.

**What was measured.** All 28 videos of the D090 draw, none missing, each one clip, 14,038
sampled instants (`results/epic_control_side.json`, `sample` and `c2_h2c_bounds`). The eight
videos D091 fetched were reused in place and their hashes match D091's fetch record; twenty
were fetched here, measured and deleted.

**C1, the control-side level.** The median clip HAL on the speed path is 0.5, with a
participant-resampled 95% interval of 0.35 to 0.7; 26 of 28 clips score and two are
`low_coverage` (`c1_level`). The arithmetic D092 fixed: NC-f can hold only if the factory
median is at least 1.0, which is below H3's window, so the reading is `jointly satisfiable`
and the control side removes none of H3's window (`c1_level.joint_with_h3`).
**The caveat that matters more than the reading:** 25 of the 26 scored clips are outside the
range the Akkas equation was fitted on (`c1_level.n_out_of_fitted_range`); the median RMS
speed is 144.0 mm/s (`c1_level.median_rms_speed_mm_s`) and the fitted range starts at 255.3
mm/s. The control-side HAL is an extrapolation of the mapping below its data. It says the
instrument reads kitchen clips as slow; it does not say how slow in units anyone validated.
The sensitivities move the median between 0.3 and 0.6 and change no reading
(`c1_level.sensitivity_not_a_reading`).

**C2, the H2c bounds.** Coverage 0.848 against the 0.6 floor and a flow-null share of 0.0013
against the 0.1 ceiling: `operable` (`c2_h2c_bounds`). The boxes are a hosted detector's, so
this is the bound with detections supplied and not a test of this project's detector stage.

**C3, discrimination against third-party verb labels: `does not discriminate`.** 27 videos
have narration segments and 14 enter with at least 40 measured instants in each set. The
median paired HAL difference, repetitive minus other, is 0.091 against the 0.5 line, with an
interval of -0.469 to 0.186; 8 of 14 differences are positive; the exact one-sided sign test
gives p = 0.395 for HAL and the same for speed alone, 0.79 each after Holm
(`c3_discrimination`). Both conditions D092 set fail. On these clips the speed path does not
read washing, cutting, mixing and the like as more hand-active than the rest of what people
do in a kitchen. That is evidence against the instrument's construct validity at the
within-corpus scale and it is reported as such. What it does not show: that a factory minus
kitchen gap is absent (NC-f's question, still unasked), or that the verb set is a valid
proxy for repetition — it was fixed from class names, and "other" kitchen activity (take,
put, open) is hand motion too. The ego-motion difference between the sets is 0.6 px/s at
the median (`c3_discrimination.median_paired_ego_motion_difference_px_s`), so head motion
does not explain the null.

**C4, two free label sources: `disagree`.** The mean absolute difference between the probe's
duty cycle and the detector contact-state duty cycle is 0.1 over 28 clips, interval 0.077 to
0.126, against 0.05 (`c4_label_sources`). The whole interval is above the line. This is not
H1a: the second source is not the registered judge and contact is not manipulation. It does
show that H1a's statistic at its registered threshold is not trivially passed by two
plausible sources on real video, and that the probe reads kitchen frames as manipulation
about nine times in ten (`side.median_duty_cycle`), which no hand label here has checked.

**Producers and refusals (P1, P2, P4).** `scripts/judge_negative_control.py`,
`scripts/compare_label_sources.py` and `scripts/score_control.py` exist, with the rules in
`src/cyclegraph/estimation/controls.py`. The judge was run: with no factory side it writes
`UNTESTED` and the reason to `results/nc_frequency.json` and `results/nc_duty_cycle.json`,
which are now tracked. `scripts/score_hal.py --aggregate` refuses a draw the labeller has not
finished, a draw with no record, a draw under another seed and a manifest that does not hash
to its record, and writes the seed and both hashes on each verdict and on
`results/factory_side.json`. Before this, at `d563e43`, labels for 120 of 200 drawn clips
aggregated as stratum `corpus` with exit 0 and so did a draw under seed 123; both were
reproduced before the change and both are tests in `tests/test_negative_control_producers.py`.
`scripts/probe_access.py` wrote `results/access_probe.json`: the factory corpus refuses an
unauthenticated request for a video shard with `GatedRepo` and serves its dataset card; the
EPIC video and detections are served. `docs/BLOCKED.md`, `docs/METHOD.md` and
`docs/HANDOFF.md` are corrected from it.

**Deviations from D092, all of them.**
1. *Cost.* D092 estimated under 3 CPU-hours. Observed: 11,328.0 CPU-seconds in Python and
   9,688.5 in the two decoders, 5.8 CPU-hours, with 9,369,037,083 bytes fetched and
   3,747,530,862 reused (`results/epic_control_side.json`, `effort`). The estimate missed
   the second decoder and the second flow pass for the sensitivity.
2. *One video was measured twice.* Before the run, the harness was tried on one D091 video
   (draw position 2) in a scratch directory, and its clip-level speed, duty cycle and HAL
   were printed and seen. No parameter, threshold or code path changed after that. The real
   run measured the video again; the two records' instants are identical, which is the only
   determinism check this entry has.
3. *Environment.* Run on CPU under Python 3.11.18 with torch 2.15.0, transformers 5.25.0,
   OpenCV 5.1.0, numpy 2.4.6 and scikit-learn 1.9.1. The tracked probe head was pickled
   under scikit-learn 1.8.0, so it loads with a version warning; D092 did not say so.
4. *No hand-count head*, as D092 declared in advance.
5. *The interval resamples clips.* The 28 videos are 28 participants, so resampling clips is
   resampling participants; had a participant appeared twice it would not have been.
6. *C3's box width.* D092 did not say which box widths scale a set's speed. The harness
   uses the median box width over that set's own instants.
7. *Contact duty cycle's source name.* The schema has no label source for a detector's
   contact state; the comparison record is built in memory under the probe's name and is
   never written.
8. *The access probe* asks for a video shard and the dataset card of the gated corpus (the
   shard path names a factory and a worker, so the record describes it in words), not
   "one file": a gated repository serves its card, and a first version that asked for the
   card read "served". The Ego4D request reaches the licence page only; whether the videos
   are served cannot be asked without credentials, and the artifact says so.
9. *The committed D092 failed one gate.* It cited `results/pilot/h1a.json` before
   `GITIGNORED-PATHS.txt` declared it, so `make validate` failed at `159ab00` on the
   cited-path gate. The declaration is in this commit.
10. *A cumulative total is not in D092.* D092 named a Holm family of two for C3. C1, C2 and
   C4 are single readings against lines fixed in advance and carry no test; nothing here is
   adjusted across the four.

**Also recorded, from an independent check of D091.** D091's mirrored-box control reads
`informative` on pairs pooled over three frame intervals
(`results/epic_instrument.json`, `m2_flow_on_real_pairs.mirrored_box_control`). An
independent reviewer recomputed it within each interval from the untracked pair records and
reported the hand-minus-mirrored difference under the 0.1 rule in every one. That was not
reproduced here and the tracked artifact does not carry the split, so D091's `informative`
should be read as resting on pooling across intervals until someone reruns it with the split
written out. A threshold mutant in `collapse_reading` that the same check found surviving is
now killed by edge cases in `tests/test_realframes.py`.

**What this is not.** Not a verdict on NC-f, NC-dc or H1a. Not an occupational exposure:
no worker, no factory and no workplace was measured, and a HAL on a kitchen clip is a
reading of the instrument. Not validation of the probe on kitchen frames. Not evidence
about the factory corpus, which stayed closed (`results/access_probe.json`).

**What it changes for the design.** Before a paid draw, three things are now known that
were not: the control side sits below the mapping's fitted range, so a factory minus control
gap of 0.5 would be easy to clear and weak as a test if the factory side is inside the
range; the instrument failed the one discrimination test it could be given for free; and
H1a's bound is tighter than two unvalidated sources achieve. Whether NC-f as registered is
still the right control is the owner's question and is not answered here.

**Reverses if:** a rerun of `scripts/score_control.py` on the same draw gives a different
reading for any of C1 to C4, in which case the artifact is withdrawn until the difference is
explained; or the owner rules as D092's clause says; or a hand-labelled sample shows the
probe's duty cycle on kitchen frames is wrong by more than 0.25, in which case C1, C3 and C4
are withdrawn as readings of the labeller rather than of the clips.

## D094 — Post hoc protocol, fixed before any annotation is downloaded: the detector reference, the hand box and two label sources against VISOR's manual hand masks and contact labels, and a power statement for the controls

2026-12-04. **Post hoc and unregistered.** `docs/PRE-REGISTRATION.md` is not edited. This
entry is the protocol. It is committed and pushed before any VISOR annotation file, frame
archive or detection file for it is downloaded; results and every deviation go in D096.
What had been read when this was written: the VISOR deposit's `README.txt` and directory
listings (file names and byte sizes of 158 annotation files and 158 frame archives, 31
participants), the VISOR paper (Darkhalil et al. 2022, arXiv 2209.13064) for the annotation
rules, and D091 and D093. No annotation file, no VISOR frame and no detection file for a
VISOR video outside D090's draw has been opened.

**Why.** Outside review (round-5 score) put three things first after corpus access: the
reference in D091 is an automatic detector whose jitter is above the median displacement;
no human label has checked the probe on kitchen frames; and H1a's rule passes a labeller
that never looks at the clip. D091 and D093 each carry a reversal clause that names a
manual reference. EPIC-KITCHENS VISOR is one: pixel masks of hands and active objects
drawn by people on sparse frames of EPIC-KITCHENS-100 videos, each hand carrying an
annotator's contact decision, served with no login from the University of Bristol
(DOI 10.5523/bris.2v6cgv1x04ol22qp9rm9x2j6a7, CC BY-NC 4.0).

**What this is not.** Not a verdict on any registered claim; NC-f, NC-dc and H1a stay
`UNTESTED`. Not an occupational exposure and not factory work. Not a validation of hand
speed: VISOR's rules keep sparse frames at least 25 frames apart (the paper, appendix on
sampling), so no manual displacement exists at the pipeline's 1/30 s interval, and none is
computed. Contact with an object is not exertion and is not the vendor's "active
manipulation"; the manual label is a reference for "a hand is touching something", fixed
by other people, and the readings below are stated against that and nothing wider.

**Known in advance from the paper, and it shapes the rules.** Hand masks include all
visible parts of the hand and arm. So a mask's bounding box is not a hand box, and the
centre of one is not comparable with a detector's box centre: **D091's clause ("the
detector's box centre is wrong by more than the jitter figure") cannot be decided from
VISOR and V1 does not claim to decide it.** The paper reports 72.7 thousand hand states of
which 67.2 thousand are in contact, so the manual label is positive on about nine frames in
ten and a labeller that always says "manipulating" will agree with it most of the time.
That is why every agreement figure below is printed beside the constant labeller's.

**Sample.** *Census arm:* every video in VISOR's train and validation annotation folders
(158 by the listing), with its hosted hand-object detection file. No draw, so nothing to
choose. *Probe arm:* one video per participant, drawn with `numpy.random.default_rng(20261204)`:
participants sorted, and for each, in sorted order, one video drawn uniformly from that
participant's sorted list. The probe needs the frames, so this arm fetches 31 frame
archives. A file that is not served is reported missing and not replaced. Frames are
mapped to the dataset's own frame numbers with the deposit's `frame_mapping.json`; a frame
with no mapping or no detection row is counted and dropped.

**Geometry.** Everything at 960x540. A manual hand is one annotation whose name is
`left hand` or `right hand`, or a glove annotation whose `on_which_hand` names a hand
(the deposit's README); its mask is the union of its polygons, filled. A detector box is a
hosted hand detection with score at least 0.5 (`MIN_HAND_SCORE`), as in D091 and D092.

**Readings, each fixed now.** Intervals are percentile intervals from resampling
participants (B = 10,000, seed 777; 31 clusters at most), on the pooled statistic unless
stated. Every threshold reading has three words: the word for clearing the line when the
whole interval clears it, the word for failing when the whole interval fails, and
`straddles` otherwise.

- **V1, is the detector a usable reference for where hands are.** A box is *supported* if
  at least 10% of its area lies on a manual hand mask; a manual hand is *found* if some box
  has at least 10% of its area on that hand's mask. Precision is supported boxes over
  boxes; recall is found hands over manual hands. Reading `usable` iff both intervals are
  wholly at or above 0.9; `degraded` iff either interval is wholly below 0.9; else
  `straddles`. Printed beside it: the share of frames with a manual hand and no box, which
  is what H2c's coverage would miss.
- **V2, how much of the box the pipeline measures is hand.** For the largest box in each
  frame (the box `residual_rms_px` is taken over), the share of its pixels on any manual
  hand mask; pooled median over frames with a supported largest box. The speed path takes
  the RMS residual over all pixels of the box. If the flow were exact and the background
  inside the box had zero residual, the RMS would be the hand's speed times the square root
  of that share. So **the geometric ceiling on gain is sqrt(median share)**, a property of
  the box and not of any flow estimator. Reading against 0.9, the line R4 used for
  "holds": `ceiling at or above 0.9`, `ceiling below 0.9`, or `straddles`. Sensitivity,
  printed and not a reading: the same share with the masks of in-contact objects added
  (a held object moves with the hand), and the share over the mirrored box of D091.
- **V3, two free label sources against the manual contact label.** Manual label of a
  frame: positive if any manual hand's `in_contact_object` is an object's id; negative if
  no hand is positive and at least one is `hand-not-in-contact`; otherwise the frame is
  unscored (hands that are all `none-of-the-above` or `inconclusive`, or no hand at all:
  the paper drops those and so does this). Sources: (a) the hosted detector's contact
  state as `in_contact` in `scripts/score_control.py` reads it, census arm; (b) the
  tracked probe head over frozen `facebook/dinov2-small`, as in D092, probe arm. For each
  source, over scored frames: balanced accuracy (mean of the two recalls), Cohen's kappa,
  and per video with at least 20 scored frames the source's positive share minus the
  manual positive share. **Reading 1, does the source carry any information:**
  `informative` iff the interval of balanced accuracy is wholly above 0.5 with Holm over
  the two sources applied by widening to 97.5% two-sided intervals; `not informative` iff
  the interval includes or is below 0.5. A constant labeller scores exactly 0.5. **Reading
  2, D093's clause:** the mean over videos of the absolute difference in positive share,
  against 0.25: `within 0.25`, `wrong by more than 0.25`, or `straddles`. If it reads
  `wrong by more than 0.25` for the probe, D093's clause fires and C1, C3 and C4 are
  withdrawn as readings of the clips, in `docs/RETRACTIONS.md`. **Reading 3, what H1a's
  statistic does with a constant labeller:** the same mean absolute difference for the
  labeller that says "manipulating" on every frame, against H1a's 0.05. Reading
  `constant labeller passes H1a's line` iff its interval is wholly at or below 0.05,
  `fails` iff wholly above, else `straddles`. This is the real-label version of
  `results/h1a_null_control.json`.
  Sensitivities, printed and not readings: `none-of-the-above` counted as contact; frames
  with no manual hand counted negative.

**Alignment check.** The frame mapping is the only thing tying a mask to a detection row.
V1's recall is recomputed with the detection row shifted by -2, -1, +1 and +2 frames. If
the unshifted recall is not the largest of the five, the mapping is suspect, V1 to V3 are
reported with the best shift beside them and none is given a word.

**P5. Power, computed before the measurement.** `scripts/power_controls.py` writes
`results/power_controls.json`, from arithmetic and the tracked control side only:
- C3's rule as D092 fixed it (exact one-sided sign test at 0.025): the smallest count of
  positive videos that passes at each n from 6 to 60, the power at true positive
  probabilities 0.6 to 0.9, and the smallest n with power 0.8 at each. The same at 0.05,
  for comparison only.
- NC-f's rule (factory median minus control median at least 0.5): the probability the
  rule returns `HOLDS` as a function of the true gap and the factory-side standard error,
  with the control side's standard error taken from the tracked interval, under a normal
  approximation that the file states. It is a threshold on a point estimate, so at a true
  gap of exactly 0.5 the rule holds half the time whatever the sample; the file prints the
  true gap needed for 0.8 and 0.95.
- V3's balanced-accuracy reading: the number of manual negatives needed for the interval's
  half-width to be at most 0.05 and 0.1 when the negative-class recall is 0.5, ignoring
  clustering, which makes it a lower bound on what is needed.
This is a statement of what the fixed rules can detect. It amends nothing; whether C3's
or NC-f's rule should change before a paid run is the owner's decision, and D096 records
what the numbers are.

**Privacy and licence.** VISOR is CC BY-NC 4.0 and its participants were filmed at home.
Nothing is redistributed: no frame, mask, polygon, label row or per-video number is
tracked. The tracked artifact `results/visor_manual_reference.json` is pooled over
participants and carries file counts, byte totals and one sha256 over the sorted
per-file hashes. Per-video records stay under the untracked `results/visor_reference/`.

**Budget and stopping.** One pass. No rerun with other thresholds after a reading is
seen, except a rerun forced by a defect, which D096 lists with what was seen before it.
Estimated before running, from the listings: 0.87 GB of annotations, under 2 GB of
detection files, 31 frame archives of 0.1 GB on average, under 2 CPU-hours, no GPU, no
model call beyond the frozen local feature extractor, $0.

**Reverses if:** the owner rules that these VISOR videos compromise NC-f's control side,
in which case the artifact is withdrawn and the code stays; or a rerun gives a different
word for any reading, in which case the artifact is withdrawn until the difference is
explained; or the VISOR maintainers correct the frame mapping, in which case all three
readings are recomputed.

## D095 — The withdrawn claims are withdrawn everywhere the tree states them, the in-tree paper is revised beside a deposit that is not, and a gate fails on the published wordings

2026-12-04. **Post hoc. No registered claim changes status** and `docs/PRE-REGISTRATION.md`
is not edited.

**Why.** `docs/RETRACTIONS.md` R4 and R5 each end by saying the paper and its PDF are not
edited because the deposit is fixed (D082). That left the withdrawal in one file and the
withdrawn statement in the paper's abstract, its contributions, its third practical rule,
the README, `docs/COVERAGE.md`, the Space's page and three docstrings. A reader who opens the
paper and not the retractions file reads a mechanism the project no longer claims and advice
it never tested. A retraction that only its own file carries is a footnote.

**What the fixed deposit does and does not fix.** D082 fixes one file at one DOI: the
deposited PDF. It does not fix `paper/cyclegraph.tex`, which is the source of the next
version. Reading "the deposit is fixed" as "the source is frozen" was a choice, and the
wrong one.

**What changed.**

- `paper/cyclegraph.tex` and `paper/cyclegraph.pdf`. The abstract, the contributions, the
  estimator paragraph, the third practical rule and the related-work sentence that said
  "proving" no longer state R4's advice or R5's mechanism. The appendix gains a paragraph,
  "Corrections to the deposited v2.0 of this paper", which says what v2.0 said, what is
  withdrawn, and what D091 saw on real kitchen video. The availability paragraph says this
  text is a working revision that has not been deposited and that the deposited PDF still
  carries both statements. No macro, table, figure or number changed.
- `.zenodo.json` is regenerated from the new abstract by `make paper`. Its `version` stays
  `paper-v2.0` because nothing new is deposited; see "what this does not do".
- `README.md` opens with what has been withdrawn and that the result is synthetic.
  `docs/COVERAGE.md`'s hand-speed row, `llms.txt`, `docs/BENCHMARK_CARD.md`,
  `scripts/build_signal.py`, `scripts/measure_flow_gain_sparse.py` and
  `src/cyclegraph/signal/gain.py` lose the withdrawn wordings.
- `space/app.js` and `space/index.html`: the page's sentences that restated R1 and R2 as
  findings are replaced, and the page names R1 to R5.
- `writing/flow-is-not-hand-speed.md` is a dated publication and its body is kept as
  published. The correction it opens with now names R4 and R5 beside R1, R2 and R3.
- Stale lines: `docs/RED-TEAM.md` gave the kitchen control's gap as 1.0, which the D016
  amendment replaced with 0.5 on the speed path (`docs/PRE-REGISTRATION.md`, Amendments);
  `docs/REPRODUCTION.md` named a scikit-learn version for the probe head that is not the
  one `constraints.txt` pins without saying so; `docs/DESIGN-V2.md` said twice that
  EPIC-KITCHENS-100 needs institutional access, which `results/access_probe.json` shows is
  false.
- `tests/test_paper.py`'s page bound goes from 14 to 15. The corrections paragraph is what
  crossed it. The alternative was to cut body text to make room for an erratum, which
  trades a claim the paper still makes for one it withdraws.

**The gate.** `scripts/validate.py` gains `retracted-claims`. `RETRACTED-PHRASES.txt` lists
the wordings that were published, as regular expressions under the retraction's number. The
gate reads every tracked text file and the PDF's text layer and fails on a match with no
withdrawal word within 400 characters, which is what lets an erratum quote the sentence it
withdraws. A file listed `as-published` is held to a different rule: any retracted wording
in it must be answered by that retraction's number in the file's first 2,500 characters.
`docs/RETRACTIONS.md`, this file, the list and `tests/` are not scanned. Run against the
tree at `c9f85af`, the commit this branch left `main` at, the gate fails, on the paper's source and PDF, the
deposit metadata, the coverage table, the Space's script, the essay and three code files;
`tests/test_retracted_claims_gate.py` holds it to failing on each published wording,
on a wording wrapped across lines, and on a withdrawal that is too far from the wording to
be about it.

**What the gate is not.** It matches wordings. A paraphrase of a withdrawn claim passes. A
withdrawal word near a match excuses it whether or not the word is about the match, and
`docs/BENCHMARK_CARD.md` showed that happening: "where the cliff is" sat within 400
characters of an unrelated R3 correction and passed, and was fixed by hand. A new retraction
is covered only when its wording is added to the list in the same commit.

**What this does not do, each with who can.**

- It deposits nothing. The PDF at the DOI in D082 still states R4's advice and R5's
  mechanism. A new version of the record needs the owner's Zenodo credential. Until then
  the in-tree PDF and the deposited PDF differ, and the availability paragraph says so.
- It does not update the hosted dataset card or the hosted Space. Both are regenerated from
  this tree (`make hf-dataset`, `space/`), and pushing them needs the owner's Hugging Face
  token, which this work did not have. The hosted copies still carry what this entry
  removed from their sources.
- It does not bump the paper's version. `.zenodo.json` keeps `paper-v2.0` beside a
  description that is no longer v2.0's abstract. That is a mismatch a depositor must
  resolve by naming the new version when one is deposited.

**Reverses if:** the owner rules that the in-tree paper must stay byte-equal in content to
the deposited one until a new version is deposited, in which case the paper edits move to a
separate erratum file and the gate's PDF scan is dropped; or the gate is found to pass a
tree that states a withdrawn claim in a published wording, in which case the list or the
window is wrong and is fixed here.

## D096 — Post hoc results under D094: the alignment check the protocol fixed does not pass, so no reading is given a word; the numbers, every deviation, and what the control rules can detect

2026-12-04. **Post hoc and unregistered.** D094 fixed the protocol in commit `19f8384`
before any VISOR annotation, detection or frame archive was fetched. This entry is the
results and every deviation. No registered claim changes status: NC-f, NC-dc and H1a stay
`UNTESTED`, and nothing in `MEASUREMENT_CARD.json` changes.

**The outcome, first.** D094 said: if the unshifted recall is not the largest of the five
frame shifts, the mapping is suspect, V1 to V3 are reported with the best shift beside them
and none is given a word. The unshifted recall is not the largest. Shifting the detection
row by one frame finds two more manual hands out of 65,911 than not shifting it
(`results/visor_manual_reference.json`, `alignment.hands_found_by_frame_shift`). So the
reading is `suspect` and **every one of the seven words D094 defined is withheld**. This
entry gives numbers and gives no word, including where a number sits far from its line.

**Why the check failed, as far as can be said.** The check was badly designed, by me, in
D094. It counts a hand as found when a box has a tenth of its area on the hand's mask. A
hand moves little in one or two frames at the video's frame rate, so a box from a
neighbouring frame still clears a tenth, and the five recalls sit within 0.002 of each
other (`alignment.recall_by_frame_shift`). The check has almost no power to tell an aligned
mapping from one that is off by a frame, and it was decided by two hands. That is a defect
in the protocol and it is not grounds to set the protocol's consequence aside: the rule was
fixed before the data, and a rule that is dropped when it bites is not a rule.

**A diagnostic added after the first look, which is not the rule and gives no word.** The
mean share of a box on the hand it best covers is a graded quantity where the recall is a
thresholded one. It is largest with no shift, and the participant-level interval of the
unshifted mean minus each shifted mean excludes zero at all four shifts
(`alignment.post_hoc_diagnostic_not_the_rule`). That is evidence the mapping is right. It
was written after the flat recalls were seen on part of the data (deviation 2), so it
cannot restore the words, and it does not.

**What was measured.** All 158 videos and all 31 participants, none missing; 40,604
annotated frames, every one mapped and every one with a detection row; 65,911 manual hands
and 61,176 detector boxes. The probe arm is the 31 videos D094's seed draws, none missing,
7,624 frames scored by the model (`sample`, `inputs`).

**V1, the detector against manual masks. No word.** Precision 0.9883 with a participant
interval of [0.9825, 0.9937]; recall 0.9193 with [0.9103, 0.9287]; 0.041 of frames with a
manual hand have no box at all (`v1_detector_as_reference`). The line was 0.9. D091's
box-centre clause is not decided here, as D094 said it could not be.

**V2, how much of the measured box is hand. No word.** The largest supported box has a
median 0.6273 of its pixels on a manual hand mask, [0.619, 0.6357]. The gain ceiling that
implies for a root-mean-square taken over the whole box, with the non-hand pixels at rest
after ego-motion subtraction, is 0.792, [0.7868, 0.7973]; with the object in contact
counted as moving with the hand it is 0.8567. The line was 0.9. VISOR's hand masks include
the forearm, so the share of the box on the hand proper is smaller than this. The mirrored
box, which the instrument check used as its background sample, has a median share of zero
on any hand (`v2_hand_share_of_measured_box`).

**V3, two label sources against manual contact. No word.** VISOR's annotators marked a
hand in contact in 0.9599 of scored census frames. Against that:

- The hosted detector's contact state has balanced accuracy 0.8195, family interval
  [0.7987, 0.8387], kappa 0.3702; it calls 0.7143 of the manual negatives negative
  (`v3_label_sources.detector_contact_census`).
- The tracked probe over frozen `facebook/dinov2-small` has balanced accuracy 0.5801,
  family interval [0.5488, 0.6129], kappa 0.0989; it calls 0.239 of the manual negatives
  negative (`v3_label_sources.probe`). On the same 31 videos the detector's balanced
  accuracy is 0.8348 (`sensitivity_not_readings`).
- Mean absolute error in a video's positive share: detector 0.0741 [0.0645, 0.084], probe
  0.0677 [0.0459, 0.0918]. D093's clause was to fire if the probe's reading were `wrong by
  more than 0.25`. No reading was given, so **the clause does not fire and it is not
  discharged either**: C1, C3 and C4 stay as D093 left them.
- A labeller that says "manipulating" on every frame has a share error of 0.0388 [0.0335,
  0.0441] on the census and 0.0327 [0.0259, 0.0393] on the probe arm. H1a's line is 0.05.

**What the third bullet means for H1a, said without a word.** On this kitchen video the
base rate of contact is so high that a constant has a smaller share error than either
source that looks at the frame, and the probe's accuracy is below the constant's
(`accuracy` against `accuracy_of_always_positive`). H1a compares duty cycle across two
label sources against a 0.05 line. Agreement in share between two sources is weak evidence
that either sees manipulation when the base rate is near one. Whether the factory corpus
has a base rate that high is not known here: the vendor's own figure is the claim under
test. This is a design concern for H1a recorded for the owner, and it amends nothing.

**P5, what the control rules can detect** (`results/power_controls.json`, written by
`scripts/power_controls.py`; arithmetic, no data beyond one tracked interval).

- C3's sign test at the 14 videos D093 had needs 12 positives, and its power is 0.4481 if
  the true share of positive videos is 0.8 and 0.1608 if it is 0.7
  (`c3_sign_test.at_the_sample_d093_had`). D093's "does not discriminate" is therefore weak
  evidence of no discrimination. Power of 0.8 needs 23 videos at a true share of 0.8, 54 at
  0.7 and 210 at 0.6 (`at_the_rule.smallest_n_for_power_0_8`).
- NC-f is a threshold on a point estimate. At a true gap equal to the line it holds half
  the time at any sample size. With the control side's standard error at 0.0893 and a
  factory side's at 0.2, a true gap of 0.684 is needed to hold with probability 0.8 and
  0.86 for 0.95; a true gap of zero passes with probability 0.0112, and 0.1625 if the
  factory side's standard error is 0.5 (`nc_f_threshold_rule`). The registration fixes no
  precision for the factory side, so the rule's error rates are not fixed either.
- An interval on balanced accuracy with half-width 0.05 needs at least 97 manual negatives
  under independence; the probe arm had 251 and the census 1,442.

**Access, re-read today.** `results/access_probe.json` was rewritten by
`scripts/probe_access.py`: the factory corpus still refuses an unauthenticated request for
a video shard, and the two public kitchen hosts still serve.

**Deviations from D094, all of them.**

1. *Two files were opened after the protocol was pushed and before the harness was
   written,* to learn their format: `frame_mapping.json` and one annotation file. The
   annotation file's field names and one video's polygon coordinates were seen. No rule
   changed.
2. *A partial look, and a rerun.* The census was started, and after the first 28 videos
   the five recalls by shift were printed and seen: they were flat, and the unshifted one
   was not the largest. No other quantity was looked at. I then added one field to the
   per-video record (`shift_common`, for the diagnostic above), stopped the census at 46
   records, set those records aside unread beyond the recalls, and ran the census again from
   the start on all 158 videos. No threshold, sample, statistic or reading rule changed
   between the two runs. D094 allows a rerun only for a defect; adding a diagnostic is not a
   defect, so this is a breach of that sentence, recorded here. Its effect on the
   predeclared readings is nil, because they are computed by unchanged code.
3. *The rule was applied to counts, and the tracked recalls are rounded.* To four decimals
   the unshifted and plus-one recalls are equal. The rule compares exact values, and the
   exact counts are tracked beside the rounded recalls so the word can be recomputed.
4. *The probe's input frames.* D092 fed the probe frames decoded from video by `ffmpeg` at
   960x540. Here they are VISOR's JPEG frames at 1920x1080, resized to 960x540 with
   area interpolation. The probe was never fitted on JPEG-recompressed input.
5. *Environment.* CPU, Python 3.11, torch 2.15.0, transformers 5.25.1, OpenCV 5.1.0, numpy
   2.4.6, scikit-learn 1.8.0, which is the version the probe head was pickled under and
   not the version `constraints.txt` pins. D093 ran the probe under scikit-learn 1.9.1 and
   transformers 5.25.0.
6. *Polygon coordinates.* D094 assumed annotations in a 1920x1080 space. The largest
   coordinate seen is 1961.0 by 1101.5 (`inputs.largest_polygon_coordinate`); such points
   fall outside the raster and are clipped.
7. *Cost.* D094 estimated under 2 CPU-hours and under 2 GB of detections. Observed: 305.5
   CPU-seconds for the census, 3,094.6 for the probe arm and 8.1 to pool, 0.95 CPU-hours;
   868,821,446 bytes of annotations, 904,927,041 of detections, 2,773,923,196 of frame
   archives and 2,822,360 for the mapping (`inputs`, `effort`). The discarded first run of
   deviation 2 is not in those totals: 85.7 CPU-seconds and 480,044,911 bytes for its 46
   videos, from records that were not kept in the tree. No GPU, no paid call, no bought
   label, no money.
8. *The tracked file gained one key D094 did not name,* `hands_found_by_frame_shift`, for
   deviation 3.

**What is not claimed.** That the detector is or is not usable as a reference. That the
box is or is not mostly hand. That either label source is or is not informative. That
D093's clause is discharged. Anything about factories, exertion, displacement between
frames, hand speed, HAL or exposure. VISOR's labels are contact, not manipulation in the
rubric's sense, and its kitchens are the population the frequency control uses as its
*contrast*.

**What a successor would need.** An alignment check with resolution, fixed before use: the
graded statistic of the diagnostic, with the rule that the unshifted mean exceeds each
shifted mean by an interval that excludes zero. Using it on these 158 videos now would be
choosing a rule after seeing that it passes. It can be used honestly on data not yet
opened, and the deposit lists annotation files for its train and val splits only, all of which
were used here, so that data is not VISOR's.

**Reverses if:** a rerun of `scripts/measure_manual_reference.py` on the same files gives
a different alignment count or a different pooled number; or the owner rules that a
two-hand margin on a check with no resolution should not withhold the words, in which case
the words are computed by `cyclegraph.signal.manualref` from the tracked intervals and
that ruling, not this entry, is what gives them.

## D097 — Worker weighting and complementary suppression are implemented, the aggregate estimand is amended before any corpus draw, and the coverage simulation gains unbalanced factory sizes

2026-12-06. **Mixed correction, post hoc measurement, and pre-corpus amendment.** No factory
corpus frame, clip, worker-level value or exposure value was read. The corpus still refuses
an unauthenticated request (`results/access_probe.json`); nothing here is a corpus
measurement. The amendment is made before access and before any registered draw.

**The two correctness defects, and the fix.**

- `build_aggregate` accepted `weighting="worker"` but computed the same clip-weighted mean
  as `weighting="clip"`. It now collapses each worker's clips to that worker's mean before
  the mean, quantiles and bootstrap when `weighting="worker"`, so duplicated footage cannot
  multiply a worker's contribution. `replicate_means` takes the same weighting so the
  published replicates reproduce the same estimand. `tests/test_aggregate.py` holds the
  difference on unbalanced input and the invariance of the worker mean to duplicated clips.
- `size_terciles` had no producer and no complementary-suppression rule. The new producer
  `build_size_tercile_outcomes` builds only the three registered strata, worker-weighted.
  If exactly one tercile is suppressed, exactly one clearing tercile is also suppressed.
  Corpus total plus two published tercile means determines the third by subtraction when
  their weights coincide, and v1.6 does not rule out configurations close enough to that
  case to make the algebra recover or tightly bound it. Suppression that can be reversed
  by arithmetic is not suppression, so the rule is deliberately conservative. `score_hal.py` writes
  the resulting rows only after every registered-draw refusal has passed. The synthetic
  registered-path fixture has four factories per tercile, so it exercises emission of
  suppressed rows and no mean; the complementary case is exercised in
  `tests/test_aggregate.py`.

**Estimand amendment (v1.6.0).** D083 showed that a worker-level bootstrap holds the 85
factories fixed. That is a defect only for a superpopulation reading; for the finite pinned
release it is the correct conditioning. The previous text never said which estimand was
meant, so v1.6.0 states it: the corpus row is clip-weighted, size-tercile rows are
worker-weighted, and both are finite-corpus estimands for the pinned release's 85
factories. The factory-resampled interval is mandatory beside the registered interval for
any superpopulation reading, but it does not replace the registered interval and does not
enter H5. Making it primary everywhere is **not** statistically justified: at stratum
sizes its simulated coverage is materially below nominal (D087), and H5 is specifically
the design effect of treating clips within workers as independent.

**Unbalanced coverage, post hoc.** D083's simulation was balanced. D097 extends
`scripts/measure_bootstrap_coverage.py` with two fixed synthetic factory-size designs,
labelled in `results/bootstrap_coverage.json` as stress cases rather than the corpus's
unknown size distribution: a mild cycle from 10 to 40 workers per factory, and a skewed
design with 60 factories of 15 workers, 20 of 30 and 5 of 100. It also separates two
meanings of "factory-level": `factory_only`, the tracked implementation, weights a
resampled factory by its observations; `factory_equal` weights every factory once. Under
the H4 variance scenario at 85 factories, coverage is read from
`results/bootstrap_coverage.json`:

| size design | worker-cluster (registered) | factory_only (size-weighted) | factory_equal |
|---|---:|---:|---:|
| mildly unbalanced | 0.352 | 0.936 | 0.935 |
| skewed | 0.278 | 0.946 | 0.943 |

Monte Carlo standard errors are in the artifact (about 0.007 to 0.015). The registered
interval still fails badly under H4 for a superpopulation reading; both factory-resampling
variants are near nominal at 85 factories under these two designs. This supports requiring
the factory-resampled sensitivity interval beside the registered one. It does **not**
support replacing the registered interval: the target is now explicitly finite-corpus,
the factory interval is short of nominal in small strata, and the size designs are chosen
stress cases rather than measured corpus fact.

**Documentation alignment.** The README no longer says the project "measures what happens"
or calls the unproduced distribution a present result; it says the corpus measurement is
blocked and distinguishes the protocol from a measured distribution. The paper source now
scopes background capture to the synthetic harness, removes the unjustified "ordinary hand
speeds" wording, and states that the under-report is not established at the pipeline's
frame interval on real video. `docs/RETRACTIONS.md` no longer describes itself as empty.
No redeposit, hosted-card update or Space update is claimed here; those remain owner
actions.

**Reverses if:** a factory-size distribution measured without reading exposure values shows
either factory-resampling variant under-covering its stated superpopulation target by more
than five points at 85 factories, in which case the sensitivity estimator is replaced and
this amendment is revisited; or the owner redefines the target as a superpopulation of
factories rather than the finite pinned release, in which case the primary interval can be
amended again before any corpus exposure value is read. The complementary-suppression rule
is reversed only if the corpus row is withdrawn or no longer published alongside strata,
and then only the rule's trigger changes, not the floor.

## D098 — Pre-corpus correction: the estimand is narrowed to the measured draw, factory-size strata are bound to the pinned-release frame, replicate evidence covers every interval, and the worker-collapsed design contrast is explicitly absent

2026-12-06. **Pre-corpus amendment and correctness correction.** No factory corpus frame,
clip, worker-level value or exposure value was read. The corpus still refuses an
unauthenticated request (`results/access_probe.json`); every input to the new tests is
synthetic. This entry is made before access, before any registered draw and before any
corpus exposure value.

**Why.** D097 called the corpus and tercile rows finite-corpus estimands, but the draw is
not accompanied by a registered probability design with computable inclusion weights for the
pinned release's workers. Its factory and worker stages are
allocation rules over capacity; the implementation neither computes nor records worker
inclusion probabilities, workers whose clips are all below the eligibility floor have zero
inclusion probability, and the seeded random choice is made only among clips inside an
allocated worker. Inverse-inclusion weights cannot repair zero-probability units, and
treating the deterministic quotas as if they were inclusion probabilities would be a
statistical label, not a design. The honest correction available without a re-draw is to
narrow the estimand. v1.7.0 does so: the corpus row is the clip-weighted mean of the measured clips in the
registered draw, and a size-tercile row is the worker-weighted mean of the measured distinct
workers in that frame-defined stratum. They are measured-draw estimands, not design-based
estimates of unmeasured clips or workers in the pinned release. The bootstrap intervals are
central 95% percentile ranges of replicate means under the registered resampling operator:
within-draw instability measures, not confidence or credible intervals. Once the draw is
measured its mean is fixed, so the intervals do not represent uncertainty about that fixed
mean and say nothing about unmeasured units. The factory-resampled sensitivity interval is
a descriptive heterogeneity contrast using the same clip or worker contribution weights as the row it accompanies; it is
not a superpopulation interval and does not enter H5.

**Factory-size strata.** D019's strata are partitions of factories by size. `score_hal.py`
now requires `--frame-manifest` for aggregation and refuses unless that file is byte-
identical to the whole pinned-release manifest whose hash the registered draw record
carries. Distinct frame workers per factory are counted from that pre-draw frame file
and passed to the tercile producer. The producer fails closed if a measured factory is
absent from that frame assignment. It no longer has a code path that can infer factory size
from the workers observed in the sampled draw.

**Replication evidence.** `bootstrap_replicates.json` is now row-indexed rather than a
single ambiguous vector. For each published corpus or tercile row it carries the exact
cluster-bootstrap replicate means behind the registered interval, the factory-bootstrap
replicate means behind the sensitivity interval, and — only where the contrast is applicable —
the iid replicate means. A suppressed or unevaluable row has explicit nulls and a reason.
This is the release mechanism because grouping keys are never released.

**Schema-bound absence.** After worker collapsing there is exactly one value per composite
worker cluster. Cluster bootstrap and iid bootstrap then resample the same vector in exactly
the same way, so their agreement is degeneracy, not evidence that clustering does not
matter. In contracts v1.6 `estimand` and `interval_type` are closed literals, the four
design-contrast fields are explicit nulls on worker-weighted rows, and those fields remain
mandatory and internally checked on clip-weighted rows. A worker row can no longer publish
design effect 1.0. A constant clip-weighted input whose iid width
is zero is unevaluable and is not published as an aggregate; a frame-defined stratum with no
measured observations is likewise unevaluable rather than a producer crash.

**Smaller correctness corrections.** Suppression reasons no longer disclose exact sub-floor
factory or worker counts; they say which floor failed. `composite_cluster_ids` rejects `/`
inside either identifier component, because otherwise different `(factory, worker)` pairs can
serialize to the same cluster key. `make paper` pins tectonic 0.15.0 and sets a fixed
`SOURCE_DATE_EPOCH`, so a rebuilt PDF is not timestamped by the build machine.

**Reverses if:** before any corpus exposure value is read, the owner pre-registers and
implements a probability sampling design with nonzero, computable inclusion probabilities
(or another design-based bridge) for the target finite-release population; then the estimand
may be restored or widened by a further amendment that names those weights exactly. If the
owner instead judges the measured-draw estimand too narrow to publish, the rows are
withdrawn rather than silently re-labelled. The factory-resampled contrast may be replaced
only by a further dated entry that states its target and weighting.

## D100 — Label-file shape and rate provenance are inferred from rows, mixed rates refuse, and the deterministic lint surface widens

2026-12-09. **Post hoc engineering correction; no published number, registered claim, seed,
threshold or measurement artifact changes.** This closes the three correctness defects left
open by D066 without reopening that review cycle.

**Artifact shape is row shape.** `verify_labels.py` no longer infers whether provenance is
required from the artifact's filename. A detection row is one carrying the contractual `boxes`
list; a manipulation-label row does not. Detection rows need no `corpus_rev` regardless of the
file name, label rows still fail closed without it regardless of the file name, and a byte
stream mixing the two shapes is refused because the artifacts are never pooled. Only counts are
printed; no clip identifier is emitted.

**Rate inference is file-wide.** `run_labeller.rate_of` now examines every clip rather than
letting the first clip stand for the file. A clip with fewer than two distinct instants is
undecidable but does not erase the evidence carried by later clips; disagreement between
clips raises `MixedRateError` and is refused before resume can delete rows. When no clip can
decide, resume drops only rate-undecidable clips belonging to the manifest, atomically, then
reads the rate again. Foreign rows in a shared output are preserved even when that means the
run still refuses. This preserves the ownership rule while making the destructive boundary
explicit.

**Lint.** The validation lint gate widened from Pyflakes-only `F` over the whole tree to
`E4,E7,E9,F` over `src`, `scripts` and `tests`. At the base the candidate set reported 17
findings: 16 `E402` imports that deliberately follow a sys.path insertion and one `E741`
ambiguous loop variable. The imports now name `E402` precisely and the variable is renamed;
the ending count is zero. A test requires every `noqa` in those directories to name a rule.
The full advisory ruff surface remains outside validation because converting broad style and
modernization findings would be unrelated churn, not artifact correctness.

**Reverses if:** a contractual schema change gives detection and label rows a different
canonical discriminator, in which case a further dated entry names it before use; or a later
review shows that file-wide rate inference rejects a lawful append format, in which case the
format is amended first and the inference is changed only against that amendment. Lint rules
may be widened further but not narrowed to hide a class once gated.

## D101 — Public traceability is generated and pinned; dynamic surfaces are named dynamic

2026-12-09. Post hoc public-surface hardening; no registered claim changes and no corpus,
pilot, human-label or external-adoption outcome is created.

The README's claim table is generated from `MEASUREMENT_CARD.json` between explicit markers
rather than paraphrased by hand. `docs/DECISIONS-INDEX.md` is generated from the append-only
decision log, and `README-NUMBERS.json` plus `scripts/check_readme_numbers.py` pin numeric
public statements to committed artifacts where a one-to-one machine-readable source exists.
`results/external_figures.json` names externally visible surfaces. The frozen pre-registration
is a post-freeze file and is byte-pinned there; dynamic landing pages and status badges are
explicitly not byte-pinned, because one fixed hash would be false.

This is a traceability control, not proof that every English sentence in the README has been
reduced to a scalar database lookup. In particular, the published-worker count 2,153 remains
a documented upstream fact in prose and decisions, not a new measurement made here.

**Reverses if:** a stronger public traceability mechanism replaces these generated surfaces,
or an externally visible artifact gains immutable content-addressed bytes that can replace a
dynamic-URL entry.

## D102 — HAL propagation is a shared pure function; the BLS days-away input remains unverified here

2026-12-09. Post hoc refactoring and source verification; no paper macro changes and no
registered claim changes.

The HAL-loss rows previously computed inline in `scripts/export_paper_tables.py` are now
computed by `src/cyclegraph/exposure/propagation.py` so the paper exporter and a future stakes
calculation share one arithmetic path. `python3 scripts/export_paper_tables.py --check` passed
after the move with the committed generated paper files unchanged. The Kapellusch cohort
article was opened at its DOI/public article page on this date and the incidence and HAL hazard
ratio passages were located. The US Bureau of Labor Statistics page cited for the days-away
median returned HTTP 403 to this machine on repeated direct attempts, including its text and PDF
variants. Under rule 5 it is therefore not `[V]` here. No stakes result depending on that input
is emitted from this branch, and no quote is copied from a secondary source as a substitute.

**Reverses if:** the primary BLS source is opened lawfully and the quoted passage verified, in
which case the blocked stakes computation may be implemented exactly against the opened source;
or if a pooled cohort with video-rated HAL gives an exposure-response relation that replaces
the observer-rated cohort for this use.

## D105 — The stakes artifact is an honest blocked partial, not a completed #17 outcome

2026-12-09. Post hoc correction of the public-surface branch; no registered claim changes and
no corpus, pilot, human-label, money-pricing or external-adoption outcome is created.

`results/stakes_sources.json` now records the opened Kapellusch passages as `[V]` and records
the BLS days-away input as machine-readable blockage: the HTML, TXT and PDF primary-source URLs
each returned HTTP 403 on 2026-12-09, no quote was opened, no value is marked `[V]`, no
secondary source is substituted, and the unverified issue value is not used as an input.
`src/cyclegraph/exposure/stakes.py`, `scripts/stakes.py` and `results/stakes.json` implement the
case arithmetic that depends only on opened inputs. Because the days-away input remains blocked,
`results/stakes.json` is explicitly `status: blocked_external_input`, `complete: false`, emits
null days-away fields, and is not the complete issue #17 outcome. The README stakes section says
the same rather than printing the inaccessible median or claiming completion.

The same correction makes the public traceability surface structural rather than registry-only:
`scripts/check_readme_numbers.py` scans for unpinned printed numbers outside the narrow
identifier/date/version/citation skip forms; `results/external_figures.json` is tracked with the
commit-pinned vernier source and dynamic surfaces named dynamic; and
`scripts/check_external_figures.py` is a read-only manual/network checker outside offline
validation. `scripts/validate.py` now carries the offline `readme-numbers`, `readme-status`,
`decision-index` and `stakes` gates. No network checker is part of `make validate`.

**Reverses if:** lawful direct access to the primary BLS release, or an owner-supplied archived
primary copy whose provenance can be checked, verifies the days-away passage; then the blocked
partial may be replaced by the complete registered arithmetic. A pooled cohort with video-rated
HAL could instead replace the observer-rated exposure-response input. A stronger traceability
mechanism could replace the scanner or external-figure registry, provided it does not weaken
the unpinned-number or dynamic-surface distinctions.

## D106 — Public-number pins are occurrence-positional, flattened external figures are exact copies, and the blocked median stays out of arithmetic tests

2026-12-09. Post hoc structural correction of the public-surface branch; no registered claim
changes and no corpus, pilot, human-label, money-pricing or external-adoption outcome is
created.

`scripts/check_readme_numbers.py` no longer treats a pin context anywhere on a line as evidence
for every occurrence of the same value on that line. A printed number is pinned only when that
numeric occurrence lies inside an occurrence of the pin's context, every pin's declared value is
checked against its source independently of the README, and a pin that covers no printed numeric
occurrence fails. Negative controls cover both a repeated but unpinned occurrence of an
already-pinned value and a repeated exact context that remains pinned.

`results/external_figures.json` now names the nested `source_figure` for each flattened figure.
`scripts/external_figure_consistency.py` is the offline canonical comparison: except for the
flattening linkage fields, the flattened record must deep-equal the named commit-pinned source
figure, including value, unit, lines, quote and immutable source metadata. The source figure's
value must also be visibly present in its exact quote, so coordinated drift of the nested and
flattened copies away from the quoted figure still fails. The network checker uses the same rule,
`scripts/validate.py` runs it offline without fetching anything, and negative controls cover
value drift, coordinated quote drift and gate surfacing. Dynamic surfaces remain explicitly
un-byte-pinned.

The stakes arithmetic test now uses a synthetic multiplication fixture rather than the
inaccessible BLS median or a pilot-derived figure, and D102 no longer republishes the unopened
median value as prose. This does not complete the blocked computation: `results/stakes.json`
remains `blocked_external_input`, with null days-away fields. Contract models are loaded lazily
by `src/cyclegraph/__init__.py` so importing the pure exposure arithmetic does not require the
contract-model dependency; asking for a contract model still imports `cyclegraph.models` and its
declared dependency.

**Reverses if:** a stronger occurrence-aware provenance mechanism replaces these pins without
allowing unpinned repeated values; or external figures are generated directly from the pinned
entries by a checked generator rather than deep-compared after flattening. The lazy model boundary
may be replaced by an explicit lightweight package boundary, but not by a return to importing the
contract models as a side effect of pure arithmetic. The blocked days-away arithmetic may be
completed only under D105's primary-source condition.

## D107 — Hosted-copy correction bytes are prepared locally, with no external write and no correction claim

2026-12-09. **Post hoc release preparation; no hosted surface changed and no measurement outcome is claimed.** The Hugging Face dataset export now carries the corrected seed-spread surface as two generated configs, `gain_seeds` and `gain_seed_intervals`, sourced row-for-row from `results/flow_gain_seeds.json` and `results/flow_gain_seed_intervals.json`; its generated card opens with a withdrawal banner before the title. The Space payload carries the same compact seed-spread data and the Space page opens with the same correction pointer. `.zenodo.json` is regenerated as `paper-v2.1` metadata from the in-tree paper source, whose working revision already withdraws R4 and R5. These are bytes prepared for an owner-approved deposit/upload, not evidence that Zenodo or Hugging Face now serves them.

`check_hosted_copies.py` is network read-only and never part of `make validate`. It fetches the Zenodo record/PDF, the dataset card/data listing and the Space page, applies the same retracted-phrase parser as the tracked-tree gate, checks the banner and seed-spread config names, and writes `results/hosted_copies.json` only when explicitly invoked with `--write`. A passing record cannot exist before the external writes and is not committed here. README lines that disclose stale hosted copies therefore remain unchanged and truthful. The release-leakage test's bare `676` substring was a false-positive defect against legitimate synthetic values such as `37.676`; it is anchored to the same unit-bearing `676 px` figure as the tracked-tree pilot-value gate, while the positive leak cases remain in force.

**Reverses if:** the owner decides not to create a permanent Zenodo v2.1 version or not to correct the hosted dataset/Space; in that case the generated v2.1 metadata is removed or re-versioned by a further dated entry and the hosted-copy disclosures remain negative. After the owner performs the external writes, the checker is rerun and its actual output, not this preparation, decides whether the README may say the copies are corrected.

## D108 — The hosted-copy checker fails closed on PDF byte mismatch and resolves Zenodo's latest version exactly

2026-12-09. **Post hoc correctness correction; no hosted surface changed and no measurement outcome is claimed.** The hosted-copy checker described in D107 computed the hosted PDF checksum but did not make byte equality with `paper/cyclegraph.pdf` a pass condition, so a mutated hosted PDF could pass when the other surfaces were corrected. The checker now carries `committed_pdf_md5`, `pdf_md5`, and `pdf_md5_equals_committed`; a mismatch makes the Zenodo surface non-passing regardless of banner, version, or retraction-text results.

The same correction makes Zenodo resolution explicit. Record `24481779` is treated as a version record when the response binds that requested identifier to `id`/`recid`, while the concept identifier is `conceptrecid`; a concept request redirected by Zenodo is still classified as a concept request. The checker follows the record's own `links.latest` relation and inspects the PDF file discovered in that resolved latest version. If the relation is absent, unreachable, malformed, or bound to a different concept record, the surface is incomplete rather than assuming that the requested record is latest or inferring an ordering locally. This remains read-only preparation: no deposit, upload, tag, release, README correction claim, or passing `results/hosted_copies.json` is made here.

**Reverses if:** the owner abandons the Zenodo/Hugging Face correction route, in which case the checker is removed or retargeted by a further dated entry; or Zenodo changes the meaning of its record type fields or `links.latest` relation, in which case the resolver is corrected only against primary API evidence and every hosted-copy result produced under the old semantics is marked post hoc and suspect.

## D109 — The held-out comparator comparison is registered in preparation, with external pins and no outcome

2026-12-09. **Protocol preparation only; no seed 1000--1019 was rendered or measured, no
external comparator ran, and `results/flow_gain_prior_methods.json` deliberately does not
exist.** `docs/DESIGN-V2.md` now carries the held-out comparator registration draft: seeds
1000--1019, v1/v2 renderers, the nine published translations, CPU execution, Farneback,
RAFT-small, GMFlow scale1, CoTracker3, zero-motion/constant-background/oracle floors, paired
seed bootstrap B=10,000 seed 777, explicit abstention semantics and exact negative README
sentences. `scripts/fetch_comparators.sh` pins UniMatch commit
`943a99006950ab6c84ea72a72beb147fdd03c19a`, CoTracker commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, and the GMFlow checkpoint sha256
`e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088`; `third_party/` is ignored
so external code and weights are not redistributed.

The harness refuses to measure unless `heldout-seeds-v1` exists and is an ancestor of HEAD.
That ordering is the substance of the freeze: maintainer-approved registration first,
owner-authorized tag and release second, only then fetching or running an arm. Development
smoke tests, if needed, are restricted to seeds 0--19 and may not be written as results. The
paired bootstrap resamples seed indices once per replicate across arms; independently
resampling arms would erase pairing. This preparation changes no registered claim, frozen
protocol text, measurement artifact, README performance table, tag or release.

**Reverses if:** the maintainer rejects or materially amends the registration before the tag;
then the preparation is marked superseded and no measurement inherits authority from it. After
the owner-authorized freeze it does not reverse: configuration changes become a new registered
comparison, and missing external assets or CPU infeasibility are recorded as limitations rather
than repaired post hoc.

## D110 — Comparator preparation correction: offline hand-box CoTracker and an executable post-freeze harness

2026-12-09. **Correction before maintainer merge, owner freeze, external comparator execution, or
any rendering of seeds 1000--1019.** D109 remains append-only and unedited, but three defects in
its preparation are corrected here before they can become frozen semantics. The registration
draft now specifies `cotracker3_offline`; explicit queries in a 20×20 regular grid inside the
hand box; reduction through the median displacement of points visible in both frames and
`_constant_field`; and abstention only when fewer than five points are visible in both frames.
The implementation no longer rasterizes or resizes a coarse whole-image grid, no longer treats
one jointly visible point as sufficient, and no longer loads the online CoTracker entrypoint.
The torch-hub reference uses PyTorch's `owner/repo:ref` form so the pinned load is executable.

The measurement script is also a runner rather than a deliberate dead end. It carries the v1
backward-warped renderer and a v2 ray-cast occlusion-aware two-layer renderer with distinct
background and foreground texture families; rolling-shutter delay, articulated hand shape and
illumination shift are stated as outside that renderer rather than silently absent. Absence or
wrong placement of `heldout-seeds-v1`, and overlap between seeds 1000--1019 and committed result
seed lists, remain refusal preconditions with exit 2. Once those gates pass there is no intentional
exit-2 refusal: missing external assets, model-load failures, renderer failures and arithmetic
failures are loud failed runs, and a successful run writes
`results/flow_gain_prior_methods.json`. None of those post-freeze paths was executed here; no
external asset was fetched, no held-out seed was rendered or measured, and the outcome artifact
remains absent.

**Reverses if:** the maintainer rejects or materially amends the registration before the
owner-authorized freeze; then this corrected preparation is superseded with D109 and no
measurement inherits authority from either entry. After the owner-authorized freeze it does not
reverse: configuration changes become a new registered comparison, and missing assets or CPU
infeasibility are limitations rather than facts to repair post hoc.

## D111 — Comparator preparation correction: the freeze gate is an exact annotated tag object and the RAFT runtime pin is self-contained

2026-12-09. **Correction before maintainer merge, owner freeze, external comparator execution, or
any rendering of seeds 1000--1019.** D109 and D110 remain append-only. Two preparation defects are
corrected before either can become frozen semantics.

First, the registration no longer cites D099 for RAFT-small: that decision is absent from this
tree. The arm now restates the real D086 CPU reproduction runtime directly — torch 2.15.0,
torchvision 0.29.2, Python 3.11 and torchvision's `Raft_Small_Weights.DEFAULT` — so the
pre-freeze registration is auditable without an unintegrated sibling branch.

Second, the freeze gate is no longer a loose name lookup. The only acceptable evidence is exactly
`refs/tags/heldout-seeds-v1` resolving to an annotated Git tag object whose direct target is a
commit ancestral to the runner's HEAD. A branch merely named `heldout-seeds-v1`, a lightweight
tag, an annotated tag to a non-commit object, and an annotated tag outside HEAD's history all
refuse; offline negative controls construct each case in a temporary repository. The future
outcome schema carries the freeze ref, tag object name and target commit so the object under
which the measurement ran can be audited. No tag was created here, no freeze was invoked, no
held-out seed was rendered or measured, no external asset was fetched, and
`results/flow_gain_prior_methods.json` remains absent.

**Reverses if:** the maintainer rejects or materially amends the registration before the
owner-authorized freeze; then this corrected preparation is superseded with D109 and D110 and no
measurement inherits authority from those entries. After the owner-authorized freeze it does not
reverse: configuration changes become a new registered comparison, and missing assets or CPU
infeasibility are limitations rather than facts to repair post hoc.

## D112 — The RAFT runtime is declared for exact synthetic-headline reproduction, while model runtimes remain outside `src/`

2026-12-09. **Post hoc packaging correction; no registered claim, measurement value, seed,
threshold or paper number changes.** D022's load-bearing rule was narrower than the way it had
been paraphrased: model runtimes must stay out of `src/cyclegraph/` so the package does not
acquire an architectural dependency on a detector or estimator. It was never a good reason for
the published synthetic RAFT arm to depend on an unversioned machine-local torch install. The
`flow` extra now pins torch and torchvision at the versions whose CPU-wheel measurement was
already recorded under D086, and `requirements-flow.txt` is an installation note rather than a
second version source. `constraints.txt` is regenerated with the prior lock as an input
constraint; a package-by-package comparison changes no pre-existing pin and adds only the flow
dependency closure. Linux resolves `+cpu` wheels and the lock contains no `nvidia-*` package.
PyTorch publishes no separate `+cpu` macOS wheel, so the ordinary macOS wheel is the correct
non-CUDA resolution there.

`make reproduce` is exact reproduction, not a smoke test: it refuses a dirty protected
artifact, refuses when torch is absent, re-measures the full Farneback and RAFT-small seed
sweeps without the carry-over path, regenerates the seed intervals and README figures, checks
the generated paper tables and Zenodo metadata, and fails on any diff in the protected
artifacts. The torch-free `--raft-seeds 0` command remains a partial development path and is
never represented as headline reproduction. The paper metadata test now reads the PDF raw date
and forces `TZ=UTC` for the human-readable representation, because the host timezone is not
part of the claim being tested.

**Reverses if:** a later decision removes the RAFT arm from the synthetic headline, replaces
the measured estimator or moves exact reproduction to a differently pinned runtime. A failure
of the full sweep to reproduce the committed artifact is a reproduction finding to be recorded
and investigated, never a reason to weaken the diff, drop RAFT or alter a seed.

## D113 — RAFT provenance is part of the synthetic flow artifact

2026-12-09. **Post hoc provenance correction; no registered claim, measurement value, seed,
threshold or paper number changes.** D112 made the RAFT runtime reproducible but left the
artifact unable to say which pinned torch runtime and checkpoint bytes the generator uses.
`results/flow_gain_seeds.json` now carries exactly `raft.torch_version` and
`raft.weights_sha256` beside the estimator name. The measurement script computes the checkpoint
hash from the file the pinned torchvision weights object loads, after model construction; a
missing checkpoint is an error rather than an empty provenance value. The no-drift test compares
the artifact back to the pre-provenance base after dropping exactly those two keys, and its
negative control changes one measured gain in a copy to show the comparison is not vacuous.

This entry does not claim that the full RAFT-inclusive reproduction has completed. The exact
outstanding workload and the trigger that closes it are recorded in `docs/REPRODUCTION.md`;
until that trigger fires the new fields are provenance metadata for the pinned generator path,
not evidence that the complete protected-artifact gate has passed. The CI reproduction job
caches `~/.cache/torch/hub/checkpoints`, so the pinned checkpoint is not re-downloaded on every
hosted exact-reproduction run. `AGENTS.md` and `llms.txt` now name `make reproduce` as the
separate RAFT-inclusive exact-artifact gate while validation remains offline and torch-free.

**Reverses if:** the RAFT arm is removed from the synthetic headline, the pinned weights object
changes, or a later decision moves provenance into a content-addressed measurement manifest.
Any numeric drift beyond the two provenance keys is a reproduction finding to be recorded and
investigated, not a reason to weaken or bypass the comparison.

## D114 — Exact reproduction is an isolated byte-hash gate

2026-12-09. **Post hoc engineering correction; no registered claim, measurement value, seed,
threshold or paper number changes.** D112's first driver judged protected artifacts with a
working-tree diff after commands that rewrote those same artifacts in place. That made the
gate depend on index/worktree bookkeeping and put the evidence bytes at risk before their
comparison. The corrected driver requires clean unstaged and staged diffs plus empty porcelain
status for the protected paths, hashes every protected artifact before measurement, copies
only tracked files into an isolated temporary tree, verifies those copies byte-for-byte, and
removes the isolated protected copies so a stale copy cannot masquerade as regeneration. The
sweep and downstream generators run only in that tree. Afterwards every regenerated artifact
must exist as a regular file and match the real artifact's sha256 and exact byte length; the
real artifacts are hashed again as well. Mutation, omission or appended bytes fail closed, and
the real protected artifacts are never rewrite targets.

D112--D115 do not retain their concurrent-branch numbers. They are renumbered from D099,
D105, D106 and D107 because D100--D111 reached `main` first; the numbering change is integration
history, not a hidden owner decision.
This correction does not claim that the RAFT-inclusive reproduction has completed. The
execution status and exact closing trigger remain those recorded in `docs/REPRODUCTION.md`.

**Reverses if:** reproduction moves to a stronger hermetic or content-addressed runner whose
inputs, runtime and outputs are all pinned. A failure to reproduce, a missing output, or a
real-artifact mutation is a finding to record and investigate, never a reason to weaken the
hash comparison, omit a protected artifact, or copy generated bytes back over the evidence.

## D115 — Exact synthetic-headline reproduction is pinned to Linux x86_64, and the artifact's declared torch version is the enforced runtime contract

2026-12-09. **Post hoc engineering correction; no registered claim, measurement value, seed,
threshold or paper number changes. No protected artifact byte changes.** D112--D114 left a
structural contradiction: CI ran the exact byte-reproduction job on both Ubuntu and macOS,
but the protected artifact embeds the generating torch build's version string verbatim
(`raft.torch_version` in `results/flow_gain_seeds.json`), the lock pins `torch==2.15.0+cpu`
off-Darwin and `torch==2.15.0` on Darwin because PyTorch publishes no `+cpu` macOS wheel, and
`scripts/reproduce.py` requires byte-for-byte equality. A macOS run therefore could not
regenerate the artifact's own provenance line, so the macOS lane was a job structurally
unable to pass -- before any numerical behavior is even considered. Numerical-library bytes
across operating systems and architectures are additionally unclaimed evidence either way.

The corrected semantic is explicit and platform-scoped. Exact reproduction is pinned to
Linux x86_64, CPython 3.11, and the torch build the protected artifact itself declares.
`scripts/reproduce.py` now reads `raft.torch_version` out of the protected artifact and
refuses -- before any measurement child starts -- when torch is absent, when the runtime
platform is outside the pin, or when the runtime torch version differs from the declared
one. The provenance D113 added is thereby executable rather than decorative: it is the
reproduction contract, not just metadata. The CI reproduce job runs on Ubuntu only, with no
`continue-on-error` and no skip; the validate job still runs on macOS, and the test suite it
runs probes the Darwin-shaped refusal directly, so the platform scope is tested on macOS
rather than silently absent. The macOS lane was removed because it could never pass, not to
hide a failure: the refusal semantics and their reasons are public in the driver, the tests
and this entry. The lock's platform split is unchanged because the `flow` extra remains
installable on macOS for the development measurement path; what that path produces there is
a measurement, never reproduction of the protected bytes.

This entry does not claim that the full RAFT-inclusive reproduction has completed on the
pinned platform either. The execution status and exact closing trigger remain those recorded
in `docs/REPRODUCTION.md`.

**Reverses if:** reproduction moves to a hermetic or content-addressed runner whose runtime
bytes are pinned across platforms, or a measured cross-platform evidence base is recorded in
a further dated entry that widens the pinned tuple. A failure to reproduce on the pinned
platform is a reproduction finding to be recorded and investigated, never a reason to weaken
the byte comparison, exempt a platform, or mutate the embedded provenance.

## D116 — Exact reproduction fixes the numerical kernel and operating-system boundary

2026-12-09. **Post hoc numerical-reproduction correction before the D112 branch lands; no
registered protocol, scene geometry, seed set, estimator, model weights, threshold or claim
changes.** D115's Linux/x86_64 and exact torch-version pins were necessary but not sufficient:
the first hosted exact-reproduction run reached the byte comparison and exposed a mismatch in
`results/flow_gain_seeds.json`. The defect class is numerical implementation dispatch, not
evidence mutation. OpenCV, NumPy, PyTorch/ATen, oneDNN, MKL and OpenBLAS all contain
CPU-feature- or runtime-dependent floating-point code paths. Exact package versions do not
select the same kernel on every x86_64 machine. The first correction pinned several of those
inputs, but independent adversarial verification rejected it because OpenCV IPP dispatch still
changed exact Farneback output bytes and OpenBLAS architecture dispatch remained dynamic. That
rejection is the reason this entry does not claim the weaker environment-only boundary.

The corrected reproduction boundary has two halves. First, `Dockerfile.reproduce` pins the
operating-system implementation by immutable linux/amd64 image digest:
`python:3.11.18-slim-bookworm@sha256:0f6686ddd2ccdb042d2b5b15f1cc6f015b2fdf5dc159fcccd9d4ad9d70904898`,
Python 3.11.18 on glibc 2.36. This matters because the pinned numerical wheels dynamically use
the operating system's libm/libc functions; CPU-kernel pinning alone does not make those bytes
or implementations portable. The image writes an exact container marker, and the measurement
refuses to write byte-reproduction evidence when that marker is absent or wrong. Docker is
therefore part of the measurement boundary, not convenience packaging. The `git` package inside
the image only enumerates tracked input files and is not a numerical input.

Second, `scripts/canonical_numeric_runtime.py` pins the floating-point execution boundary inside
that operating-system image and refuses CPUs below the declared x86-64-v2 baseline. The artifact
records the boundary in `numerical_runtime`: OpenCV's own
dispatched SIMD above its SSE3 baseline is disabled, OpenCV IPP is disabled rather than left to
host selection, NumPy dispatched SIMD above the x86-64-v2 baseline is disabled, ATen is pinned
to its default CPU capability with a runtime readback, oneDNN is capped at SSE41, MKL
conditional numerical reproducibility is pinned to SSE4.2, OpenBLAS is pinned to its Nehalem
kernel architecture, and OpenMP/MKL/OpenBLAS/NumExpr plus the OpenCV and torch intra-op/inter-op
thread counts are pinned to one, and Python hash randomization is fixed as a process-level
byte-reproduction input. `torch.use_deterministic_algorithms(True)` is enabled for the
RAFT process, and torch thread/deterministic/capability values are read back before the model is
built. OpenCV's thread setter is also read back. `scripts/reproduce.py` passes this environment
to the full measurement and downstream regeneration commands. The measurement command refuses to
write a byte-reproduction artifact outside that environment and container, so the provenance is
executable rather than decorative.

`make reproduce` now builds the pinned dependency image and runs the isolated byte reproduction
inside it through `scripts/reproduce_container.sh`. The repository is mounted read-only, torch
weights use an explicit cache mount, git optional locks are disabled, and a linked worktree's
common git directory is mounted read-only at its unchanged path so input enumeration remains
exact. The driver imports `src` from the isolated tracked copy through `PYTHONPATH`, and the
image removes its build-time project snapshot so source input cannot silently fall back to
whatever happened to be installed when the image was built. Validation remains offline,
torch-free and container-free; only exact byte reproduction
uses the container. The measurement command itself refuses outside the container rather than
writing an artifact whose static provenance would falsely claim the canonical operating-system
boundary.

The claim remains narrow. This is not proof that every floating-point implementation on every
computer is identical, and it does not widen the package-version, torch-version or checkpoint
pins. It fixes the known operating-system math-library boundary and the known dynamic CPU kernel
and threading degrees of freedom inside the pinned software stack. A reproduction mismatch under
this boundary remains a finding to investigate exactly; it is never a reason to weaken the byte
comparison or silently update the artifact.

**Execution status, 2026-12-09:** the final generation under this exact boundary completed at
23:35:39Z in the pinned container after roughly 37 minutes of measurement execution. It ran the
fixed workload of 940 Farneback measurements and 99 RAFT-small CPU inferences. The regenerated
`results/flow_gain_seeds.json` has sha256
`0affb07e4ad7d06944cd8ea83ad9e2269307775fa9aa7a27c1b9d049542548aa`. Against the pre-correction
artifact, exactly one stored scalar changed: width-960 seed 13, the first coarse-grid gain moved
from 0.9962 to 0.9961. The downstream seed-interval artifact, README figures and generated
paper-table bytes were unchanged. `results/flow_gain_sparse.json` changes only its comparison metadata: the canonical
published rows now exactly match the stored sparse Farneback rows, so `values_differing` moves
from 1 to 0 and `max_abs_difference` from 0.0001 to 0.0; no sparse measurement row changes.

The pending execution gap closed on this machine at 2026-12-10T00:55:41Z: a complete isolated
`TZ=Asia/Tokyo make reproduce` exited 0 under the final boundary. It re-ran the full workload,
regenerated the protected headline artifacts in the isolated copy, and passed the exact
sha256-and-length comparison for every protected artifact while the real evidence bytes were
not rewrite targets. This is one completed reproduction execution on the original development
host, not independent or hosted-runner evidence.

**Reverses if:** reproduction moves to a stronger hermetic content-addressed CPU runtime, or the
numerical measurement is redesigned around an exact arithmetic representation that does not
depend on these floating-point kernels.

## D117 — glibc/libm IFUNC masking and bitwise probe gates narrow the exact-reproduction boundary

2026-12-10. **Post hoc numerical-reproduction correction; no registered protocol, scene geometry,
seed set, estimator, model weights, threshold or scientific measurement semantic changes. This
entry records the corrected execution boundary before the affected headline artifact is
regenerated; it does not by itself claim a completed regeneration or reproduction.** Independent
verification of D116 demonstrated that the pinned container still left glibc/libm IFUNC selection
host-feature-dependent inside the accepted x86-64-v2 envelope, and that this dispatch reached
`np.arctan` in the measured projection path. The correction is therefore structural for the
glibc/libm dimension but deliberately narrower than "all CPU dispatch is fixed."

`scripts/canonical_numeric_runtime.py` and `Dockerfile.reproduce` now carry the exact process-start
control `GLIBC_TUNABLES=glibc.cpu.hwcaps=-AVX,-AVX2,-FMA,-FMA4,-AVX512F,-AVX512CD,-AVX512BW,-AVX512DQ,-AVX512ER,-AVX512PF,-AVX512VL`.
The namespace is `glibc.cpu.hwcaps`; the visually similar `glibc.tune.hwcaps` is not a control.
In glibc 2.36 the scalar double-precision transcendental selector falls back to SSE2 when these
AVX/FMA/AVX512 feature inputs are masked. SSE4.1 is deliberately not masked because it is part of
the accepted x86-64-v2 floor. Accordingly the honest claim is mixed: scalar libm is constrained
to SSE2, while low `_ZGVb` vector-libm selection is constrained to the x86-64-v2 low-ISA boundary,
not to universal SSE2. `MathVec_Prefer_No_AVX512` is a real libmvec preference input, but it is
dominated because both AVX512F and AVX512DQ are masked.

`scripts/canonical_numeric_probe_contract.json` is a tracked reference contract, not a circular
copy of one observed run. It declares exact input hashes, output hashes, byte lengths, dtypes,
shapes, endianness, memory order and NaN-bit handling for fixed scalar-libm, NumPy-ufunc,
projection-geometry, rendering, OpenCV-Farneback, torch-kernel and control-state behavioral
probes. The measurement verifies the non-torch probes before argument parsing/measurement and
again immediately before serializing evidence; any missing contract, absent key, input-hash or
output-hash mismatch, wrong metadata or exception refuses the write. The torch probe runs after
the torch capability, thread and deterministic-algorithm readbacks and before RAFT inference.
It covers fixed small convolution, GEMM/reduction, interpolation and arithmetic kernels; it is
not a full RAFT inference probe. `scripts/reproduce.py` requires the protected artifact to declare
the same contract hash and exact pre/post readbacks, so probe provenance is executable rather
than decorative.

The probes are fail-closed tripwires over exercised paths. They are not proof that all NumPy,
OpenCV, OpenBLAS, oneDNN/ATen or other dependency dispatch is controlled. Raw CPUID inside
dependencies, unexercised dispatch paths, MXCSR/FTZ/DAZ transient mutation, CPU errata or
emulation, and dependency behavior outside probe coverage remain residual risks. The pre/post
checks cannot detect a transient numerical-state change introduced and undone between them. Final
protected-artifact byte equality remains the ultimate reproduction gate.

The host-conditional container negative control is `scripts/check_glibc_negative_control.py`. On
an AVX/AVX2/FMA host the wrong `glibc.tune.hwcaps` namespace leaves high-ISA numerical dispatch
available and changes scalar/NumPy probe hashes from the canonical contract, while the canonical
value matches it. The control also records an FMA-only mask and the canonical list with the FMA
item removed. That last variant is evidence rather than a required difference: with AVX and AVX2
still masked it cannot reselect the FMA implementation, and on the development host the AVX and
SSE2 scalar outputs agree on the exercised inputs. Treating equality there as failure would be a
false test of the wrong comparison.

**Reverses if:** reproduction moves to a stronger hermetic or content-addressed numerical CPU
runtime, or a later dated entry replaces this probe contract under a new schema and explicitly
marks every affected artifact post hoc. A probe or final byte mismatch is a reproduction finding
to investigate, never a reason to weaken the comparison, mutate evidence bytes, or broaden the
claim beyond the enumerated boundary.

## D118 — D117 regeneration delta and artifact disclosure

2026-12-10. **Post hoc numerical-reproduction evidence regeneration; no registered protocol,
scene geometry, seed set, estimator, model weights, threshold or scientific measurement semantic
changes.** D117's corrected boundary was implemented before this regeneration. The first corrected
container measurement execution failed closed before RAFT inference or artifact write because the
probe repeated PyTorch's one-shot interop-thread setter after the RAFT loader had already set the
same canonical value. No protected artifact bytes were mutated. The harness-ordering defect was
corrected with regression tests, and the second execution completed with `rc=0 elapsed=2599s` from
`2026-12-10T03:47:25.839461884Z` to `2026-12-10T04:30:44.262198995Z`.

The pre-correction evidence bytes remain in git history at
`5a6edec28a6b2b815061d78e48a6ddfb32cc916e:results/flow_gain_seeds.json`. The machine-readable
exact scalar-leaf delta is `results/flow_gain_glibc_correction_delta.json` (sha256
`12445a43420a4a42d031d88f3007f04e6544a9d98e4c4717677b8aaa78bad0f5`,
118869 bytes). Zero measurement scalar leaves differ. The artifact change is provenance/probe disclosure, not a measured gain, knee, crossing or floor-value change.
The delta counts are: measurement scalar differences
0, provenance scalar differences
0, other scalar differences
0, measurement key additions
0, provenance key additions
706, other key additions
0, measurement key removals
0, provenance key removals
0, other key removals
0. Provenance additions are the glibc tunable and exact pre/post
non-torch plus torch probe readbacks; they are not measurement movement.

| artifact | before sha256 / bytes | after sha256 / bytes | relation |
|---|---|---|---|
| `results/flow_gain_seeds.json` | `0affb07e4ad7d06944cd8ea83ad9e2269307775fa9aa7a27c1b9d049542548aa` / 46227 | `220b623dc925c77d5740e5c4e44df0ecffc695d19f0ea8d4dc10b37ec90d6ae1` / 84502 | changed |
| `results/flow_gain_seed_intervals.json` | `6546fd0f9a27277b73c5ac458306202235216f3e73ffd1b791c0d7260bd8b4bd` / 3901 | `6546fd0f9a27277b73c5ac458306202235216f3e73ffd1b791c0d7260bd8b4bd` / 3901 | byte-identical |
| `docs/assets/fig-flow-gain-light.svg` | `1055dfbc0e26f97ff597cf9bfac85bba2299147070e41f56a9aea0693e374370` / 3341 | `1055dfbc0e26f97ff597cf9bfac85bba2299147070e41f56a9aea0693e374370` / 3341 | byte-identical |
| `docs/assets/fig-flow-gain-dark.svg` | `315d33dabede7d2ff8df5f4bf4ddee0f7db17c6f7481cddb7f33d4d3250ec0b0` / 3341 | `315d33dabede7d2ff8df5f4bf4ddee0f7db17c6f7481cddb7f33d4d3250ec0b0` / 3341 | byte-identical |

Downstream protected artifacts were regenerated inside the same corrected container boundary.
Byte identity or change is exact in the table. `results/flow_gain_sparse.json` was not rewritten
as part of this disclosure; its reference-arm consistency remains a validation gate rather than
a license to mutate it without need. The probe contract remains
`scripts/canonical_numeric_probe_contract.json` sha256
`95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044`. The narrowed limitations in
D117 remain in force: raw CPUID in dependencies, unexercised dispatch paths, MXCSR/FTZ/DAZ
transient mutation, CPU errata/emulation and dependency behavior outside probe coverage are not
claimed controlled.

**Reverses if:** a later dated entry supersedes the probe contract/schema or numerical runtime,
or an independent exact reproduction at this boundary fails. Any such failure is evidence to
investigate, not a reason to weaken comparisons or mutate protected bytes.

## D119 — Arbitrary heterogeneous-host byte reproduction is falsified; scientific reproduction is predeclared semantic numerical replication

2026-12-10. **Post hoc numerical-reproduction governance correction before the D112 branch
lands; no registered protocol, scene geometry, seed set, estimator, model weights, threshold
or scientific measurement semantic changes. No protected measurement artifact bytes are
edited, regenerated or overwritten by this entry or its implementation.** This entry is the
governance correction the two independent numerical-portability audits required before any
code: it narrows the claim first.

**What is falsified.** Arbitrary heterogeneous-host byte reproduction of the protected
synthetic-headline artifacts is falsified as a claim and is no longer claimed. Two hosted CI
observations decide it. First, an earlier hosted exact-reproduction run failed a small torch
numerical probe before any RAFT inference, after spending the Farneback sweep: the probe
verification was wrongly coupled to RAFT weight loading inside `_load_raft_cpu`, so a torch
numerical incompatibility on the hosted machine was discovered only after the expensive
non-torch work. Second, one completed hosted reproduction regenerated the protected artifact
with identical byte length and identical provenance but exactly one measurement scalar moved
at one least-significant displayed unit (0.9831 to 0.9832). A container pins userspace bytes;
it does not pin CPUID, CPU vendor/model/stepping, microcode, cache topology or implementation
errata, and GitHub-hosted `ubuntu-latest` is heterogeneous hardware nobody controls. No
additional environment-variable pinning can honestly convert that into arbitrary-host byte
equality, because the remaining dispatch layers (proprietary host-dispatching MKL/oneDNN
inside the pinned wheel among them) are not controlled by the enumerated variables. The
issue requirement of a green arbitrary-host byte-byte CI reproduce job is therefore honestly
blocked and infeasible as stated; it is not silently satisfied, and no lane in CI is named or
shaped as that gate any more.

**What the existing artifact bytes are.** `results/flow_gain_seeds.json` and every protected
artifact are immutable reference evidence. They must not be edited, regenerated in place or
overwritten to force a gate green — not on this branch, not later. The D116/D117 in-branch
regeneration was a disclosed numerical-boundary correction recorded in D116/D118 with an
exact machine-readable delta (`results/flow_gain_glibc_correction_delta.json`) before this
branch landed, not a forced-green mutation; the single disclosed scalar movement there
(width-960 seed 13, first coarse-grid gain 0.9962 to 0.9961) is measurement-evidence history
and stays exactly as disclosed. Those bytes are now frozen reference evidence: the semantic
replication lane compares independent regenerations against them and never writes to them.

**What byte equality can still mean.** Byte equality is at most machine-class-scoped
provenance: exact environment plus exact measured machine fingerprint class. No fixed
canonical runner currently exists — there is no registered machine class, no owned hardware
and no CI runner whose vendor/family/model/stepping is stable enough to name — so byte
reproduction is not a CI gate at all. `make reproduce` remains available locally as the
machine-class provenance lane: a pass on one machine is repeatability evidence for that
machine, never a portability theorem, and a hosted `ubuntu-latest` run is not that gate.

**What scientific reproduction means.** Scientific reproduction is separately governed as
independent numerical replication under predeclared semantic tolerances.
`scripts/semantic_reproduction_contract.json` fixes the tolerances before replication
outcomes are inspected, justified from the stored quantization and reporting precision of
each field (`src/cyclegraph/signal/gain.py` rounds displacements and knee/crossing positions
to 3 decimals and gains to 4; spread statistics propagate the underlying per-seed quanta),
consistent with the strictest coherent rule the adversarial audit states: exact equality for
structural, identity, count, seed, model, weights, geometry-specification and arm-presence
fields; at most one least-significant displayed unit for quantized scalar fields, except
spread statistics over coarser-quantized inputs whose tolerance is the underlying quantum;
provenance exact unless explicitly classified otherwise. The comparator
`scripts/compare_flow_gain_semantic.py` fails closed on missing or extra keys, absent
tolerances, uncovered leaves, NaN or infinity, type changes and its own errors. Every
tolerated movement is enumerated in the machine-readable replication report; nothing
tolerated is invisible, and semantic agreement is never labelled byte reproduction. The
hosted CI lane is converted to this semantic gate (`make replicate-semantic`) and uploads
its report pass or fail; byte equality of every regenerated file is recorded in the report
as provenance only. Downstream figures, tables and metadata are never demanded byte-identical
across numerically distinct regenerations: the lane instead proves pipeline consistency by
re-running the downstream generators over the immutable reference input bytes and requiring
the pure downstream outputs to regenerate byte-identically, so a figure or table difference
is exactly explained by an enumerated tolerated scalar movement rather than hidden.

**What the probe corrections are.** The probe-ordering and diagnostic corrections are
engineering corrections, not measurement-outcome changes: the torch numerical probe now runs
as a separate-process preflight (`scripts/preflight_torch_numeric_probe.py`) before any
Farneback sweep work, downloads no RAFT weights, is re-verified in-process after inference
but before artifact write, and emits per-component diagnostic hashes (convolution,
GEMM/reduction, interpolation, arithmetic) plus a sanitized host fingerprint
(`scripts/host_fingerprint.py`: CPU vendor/family/model/stepping, microcode where visible,
topology/cache summary, kernel, container marker — never hostname, address or tenant
identity) so a failure is attributable. The committed probe contract and the artifact's
embedded probe provenance are unchanged, and a probe pass remains a tripwire pass, never
proof of full RAFT bitwise portability. Realistic mechanism probes whose ISA/MKL sensitivity
is negative-controlled (wrong oneDNN ISA, wrong or removed MKL control, wrong ATen
capability, wrong OpenCV state) are a diagnostic matrix, not a contract change: changing the
contract hash would invalidate the immutable artifact's own embedded provenance, so any such
contract regeneration is a future dated decision with exact delta disclosure, not this lane.

**What is not claimed.** Not arbitrary-host byte equality; not portability of MKL/oneDNN
dispatch; not that qemu or a container virtualizes hardware; not that one hosted pass on one
random runner is cross-host evidence of anything beyond that one sample. The residual risks
D116/D117 enumerate (raw CPUID in dependencies, unexercised dispatch paths, MXCSR/FTZ/DAZ
transient mutation, CPU errata/emulation, dependency behavior outside probe coverage) remain
in force.

**Reverses if:** fixed canonical hardware is procured and fingerprinted tightly enough to
refuse drift, at which point byte reproduction may be re-registered as a machine-class gate
under a new dated entry; or the numerical measurement is redesigned around an exact
arithmetic representation; or a future entry supersedes the semantic contract — but only by
a new dated entry written before the outcomes it adjudicates are inspected, never by editing
tolerances after the fact.

## D120 — Post-outcome correction: mechanism-negative-control repair, derived-spread consistency, and protected report outputs

2026-12-10. **Post hoc engineering and governance correction after adversarial verification
of `f9504ba1fa9d3c53a876e55ef32a48edb852e310` and after completion of that lane's local
semantic replication evidence; no registered protocol, scene geometry, seed set, estimator,
model weights, threshold, scientific measurement semantic, or protected measurement artifact
bytes are edited, regenerated or overwritten by this entry or its implementation.**

**Ordering exactly.** D119 and the leaf tolerances in
`scripts/semantic_reproduction_contract.json` were authored in the `f9504ba` correction
before that lane's completed local replication outcome existed, but the decision and the
implementation landed in one commit, so the commit itself cannot independently prove
authorship-before-output ordering. That weakness remains disclosed rather than rewritten.
The completed replication report for `f9504ba` (sha256
`5da6a26f48478c5ed288ccb23a6723bc3261616cbfe1b6a79631090317221850`) has verdict pass, zero
failures, zero tolerated movements, and byte equality for both measurement artifacts. It is
execution evidence for the measurement numerics of `f9504ba` under the contract then in
force; it is not evidence for the corrected mechanism probe or comparator code governed
here. This D120 is written after the adversarial rejection and after that completed outcome
was inspected. Its aggregate/per-seed consistency control is therefore a **post-outcome
tightening**, not retroactive pre-outcome governance, and future replication outcomes are
adjudicated under it only from this entry forward.

**What is corrected.** First, the realistic mechanism-probe worker omitted its own hash
import, so the ISA/MKL/ATen/OpenCV matrix could not run at `f9504ba` even though the
implementation report described results from it. The worker is repaired, dependency-light
smoke and static undefined-name regression gates now exercise the worker in `make validate`,
and a worker error makes the matrix fail closed rather than masquerading as diagnostic
evidence. The matrix remains host-conditional diagnostic evidence only.

Second, the spread-statistic tolerance exception is retained because it is the scientifically
correct propagation rule: knee, collapse and crossing inputs are stored at a 0.001 px quantum,
while their mean, standard deviation and extrema are displayed at four decimals, so one
underlying per-seed quantum movement can propagate into those aggregates. What was wrong was
leafwise acceptance. The comparator now recomputes the mean, standard deviation, extrema and
counts exactly from the per-seed rows inside each artifact. An aggregate movement without the
corresponding per-seed derivation — including the verifier's independent
`/raft/by_width/960/knee_px/mean` movement — is internally inconsistent and fails even when
its size is inside the aggregate leaf tolerance. This tightens acceptance; it does not widen
any tolerance and does not change measurement generation.

Third, `scripts/replicate_semantic.py --report-out` explicitly refuses exact, aliased,
symlink-resolved or existing-hard-link paths to protected reference artifacts. Reference
bytes are never report rewrite targets.

**What is not claimed.** No new end-to-end replication sample is claimed by this governance
entry itself, and the completed `f9504ba` report is not relabelled as validation of the newly
edited probe or comparator. Measurement-generation code is unchanged, so the full costly
measurement is not rerun merely to validate a comparator tightening; focused comparator
negative controls are the required evidence for that tightening. Any future replication that
is not byte-identical must be adjudicated by the corrected comparator. Nothing here
establishes arbitrary-host byte reproduction, a canonical runner, dependency portability, or
a cross-host root-cause proof.

**Reverses if:** a later dated entry written before the outcomes it adjudicates changes the
semantic contract or derived-artifact schema, with exact machine-readable delta disclosure;
or the measurement is redesigned so spread statistics are no longer deterministic functions
of per-seed rows. A weakening of this post-outcome tightening may not be applied to evidence
already generated under it.

## D121 — Post-outcome correction: exact probe bytes are semantic-lane diagnostics, controls remain the gate

2026-12-10. **Post hoc engineering and governance correction after the hosted semantic lane
failed before measurement on an AMD EPYC runner inside the pinned container; no registered
protocol, scene geometry, seed set, estimator, model weights, scientific tolerance, derived-
spread consistency control, or protected measurement artifact bytes are edited, regenerated or
overwritten by this entry or its implementation.**

**Ordering exactly.** This entry is written after the hosted failure report showed that the
fixed `torch_kernels` numerical output hash differed between the reference Intel host and the
AMD host, and before any corrected-driver end-to-end semantic replication outcome exists.
It therefore governs future replication adjudication only. It is not evidence that the
corrected driver has completed end to end, and no such completion is claimed here.

**What is corrected.** D119/D120 made the scientific gate the frozen semantic comparator, but
the implementation still coupled that lane to exact bitwise torch probe enforcement. That was
structurally inconsistent: exact probe output bytes are already known to be host-dependent
provenance on heterogeneous hardware, while the scientific question is whether regenerated
measurement values agree within the governed contract. The byte lane keeps exact fail-closed
probe enforcement. The semantic lane now uses an explicit diagnostic preflight and measurement
mode in which a well-formed numerical probe `output_sha256` mismatch is recorded as exact-
contract provenance and never called an exact pass, while measurement proceeds to the semantic
comparator.

The exception is deliberately narrow. Probe import failure, a crash, malformed or absent
machine-readable output, missing or wrong canonical container/runtime controls, wrong torch
version, failed thread/env/oneDNN/MKL/ATen/OpenCV readbacks, changed fixed input bytes or
hashes, changed probe membership, output byte length, dtype, shape, endianness, memory-order
metadata, or probe schema still fail before measurement. Within one measurement run, pre/post
probe instability still fails before artifact write. The comparator contract declares only the
fixed probe `output_sha256` leaves as diagnostic provenance; every scientific measurement leaf
remains under its frozen exact/quantized rule, and the D120 aggregate/per-seed consistency
control is unchanged. The machine-readable delta is exactly three added `diagnostic` rules —
`/numerical_runtime/numeric_probe_pre_measurement/probes/*/output_sha256`,
`/numerical_runtime/numeric_probe_pre_artifact_write/probes/*/output_sha256`, and
`/raft/numeric_probe_torch/probes/*/output_sha256` — plus decision/explanation metadata and a
semantic-contract `schema_version` change from 1 to 2 and contract-name change to
`cyclegraph-semantic-reproduction-v2` because the rule-kind vocabulary changed.
No existing exact rule, quantized tolerance, quantization justification, or derived-spread flag
is edited.

**What is not claimed.** Not arbitrary-host byte equality, not a corrected-driver end-to-end
replication, not portability of MKL/oneDNN/ATen dispatch, and not a root-cause attribution to
CPU vendor. Exact-output mismatch provenance never hides a measurement movement: tolerated
movements remain enumerated, movements beyond the frozen tolerances fail in the semantic
comparator, and internally inconsistent derived spreads fail exactly as under D120.

**Reverses if:** fixed canonical hardware makes exact probe output bytes a meaningful machine-
class semantic control under a new dated entry; or the probe schema changes so the narrow
diagnostic patterns no longer denote only host-dependent output bytes; or a future pre-outcome
entry supersedes the semantic contract with exact machine-readable delta disclosure.

## D122 — Prefreeze Ego4D control harness: offline adapter, validation, and fail-closed gates only

2026-12-10. **Pre-outcome engineering governance before any real Ego4D licence-acceptance
attestation, registered control sample, licensed frame access, control-side measurement
artifact, exposure outcome, or NC-dc verdict exists in this lane. No frozen pre-registration
text, registered threshold, control-corpus choice, sample size, sample seed, sample member,
label-source decision, factory-side admissibility rule, measurement artifact, or protected
evidence is edited, created, regenerated, or overwritten by this entry or its implementation.**

**What is fixed.** `scripts/ego4d_control.py` is preparation machinery only. Its adapter reads
owner-prepared metadata rows and can write only an explicitly unregistered candidate manifest:
it performs no filter, shuffle, cap, seed use, reordering, download, media read, or
sample choice. Manifest validation checks schema, internal consistency, local-path shape,
positive time/geometry fields, uniqueness, and exact agreement between the registered boolean
and registration marker; a valid unregistered manifest is only a candidate, never a registered
sample. Preflight requires all governance inputs as explicit arguments, requires the manifest
to carry registered status plus a decision id and registration evidence hash, requires the owner's machine-
readable licence attestation, and only then reads already-local media bytes to bind them to
the registered hashes. It never downloads and stops before media verification when a
governance gate fails. An optional factory-side input must be registered, on the primary
mapping, and label-source compatible. A successful preflight writes only a local work order
outside `results/`; it is not a control side, not exposure evidence, and not a verdict.

**What is not claimed or authorized.** The licence attestation schema does not prove legal
acceptance; it can only record that the owner says the external browser act happened. The
manifest registration marker does not create registration; it can only repeat evidence of a
decision made elsewhere. The harness does not implement or authorize frame decoding,
detection, labelling, scoring, aggregation, publication, or a verdict. It does not measure
Ego4D and does not make NC-dc tested. The future measurement runner must use the registered
factory-side pipeline boundary, and `scripts/judge_negative_control.py` still requires both
registered sides on one mapping and one label source. No sample-design default is introduced:
sample membership, sample size, seed use, source revision, media location, licence input, and
label source remain external explicit inputs subject to their own governance.

**Reverses if:** a later dated entry written before the first real licensed media access or
control-side output it governs changes these harness schemas or gates with exact disclosure;
or the Ego4D control sample and measurement protocol are registered under a superseding dated
entry. A weakening of these gates may not be applied retroactively to any output produced
under them.

## D123 — Static consistency corrections: contract revision marker, dynamic handoff wording, and retraction-aligned paper/README prose

2026-12-10. **Post hoc documentation and provenance-marker correction only; no frozen pre-registration text, contract schema field, measurement input, protected artifact byte, scientific outcome, semantic-reproduction tolerance, or blocked external input is edited, created, regenerated, or completed by this entry or its implementation.**

**What is corrected.** Three static surfaces had drifted from evidence already in the tree. First, `src/cyclegraph/models.py` still declared `contracts/v1.5` while `CONTRACTS.md`'s changelog and the model schema already carry D098's `contracts/v1.6` fields (`estimand`, `interval_type`, and worker-weighted null design contrasts). The marker and module orientation are aligned to the changelog; this is not a schema revision and does not retroactively change any record. Second, `docs/HANDOFF.md` carried a transcribed test count that was true when written and stale after later lanes. It is replaced by dynamic wording that points to the gate rather than introducing a new fragile count. Third, the paper limitations still said sparse point trackers were untested even though the same source's correction appendix and `results/flow_gain_sparse.json` record that pyramidal Lucas--Kanade was run post hoc on the synthetic harness. The limitation now distinguishes that narrow synthetic result from the still-untested global-matching family and from any real-video conclusion. README's post hoc artifact note is aligned with the same state: the deposited v2.0 PDF was not rebuilt, while the in-tree working revision does cite the sparse-result artifact in its correction appendix.

**What is not claimed.** No issue is closed. The correction is not corpus measurement, external validation, hosted-copy correction, exact byte reproduction, semantic replication execution, a contract v1.7, or BLS input access. `results/stakes.json` remains `blocked_external_input` with `complete: false`; the reproduction hook checks bytes and never completes the artifact. The deposited v2.0 PDF and hosted copies remain uncorrected until owner-authorized external writes.

**Regression rule.** Focused static tests must fail when the contract marker no longer matches the changelog, when a transcribed handoff test count returns, when the paper again calls the already-run sparse arm untested, when README again conflates the deposited PDF with the in-tree working revision, or when the blocked stakes artifact is represented as complete. Mutation tests exercise those failure modes on copies/strings rather than by mutating evidence.

**Reverses if:** a later dated entry changes the contract changelog or schema with exact disclosure, a future paper revision changes the evidentiary state of sparse or global-matching methods, the owner-authorized hosted correction is actually written and verified, or a future reproduction design supersedes D119-D121. No weakening may be applied retroactively to evidence already governed by those entries.


## D124 — Prefreeze held-out comparator corrections: exact decision rules, asset/runtime governance, and no-resolution licence blockers

2026-12-11. **Correction before maintainer merge, owner freeze, external comparator execution,
any download of GMFlow or CoTracker weights in this lane, or any rendering of seeds 1000--1019.**
D109-D111 remain append-only. This entry supersedes their preparation before freeze because an
audit found that issue #18 and the canonical registration did not test the same primary
hypotheses, numeric decision rules were absent, the floor-separation estimand was logically
backwards, CoTracker weight bytes were mutable and unverified, canonical numeric-runtime
controls were not wired into the comparator, infrastructure failure and scientific abstention
were conflated, CoTracker's own visibility/δ-threshold metrics were incomplete, the seed scan
was non-recursive and worktree-dependent, outcome tracking/reproduction governance was
incomplete, GMFlow resize-versus-pad semantics were ambiguous, and v2 was not a static-camera
moving-hand renderer.

**What is fixed before implementation.** The corrected preparation in `docs/DESIGN-V2.md` keeps
seeds 1000--1019, both 960×540 corpus-lens renderers, the nine translations, the 1/30 s pair
interval, shared paired rendering, CPU execution, the registered arms/floors/oracle ceiling and
paired bootstrap B=10,000 seed 777. It specifies v2 exactly as an occlusion-aware ray-cast
camera-motion renderer and explicitly makes no static-camera moving-hand claim. GMFlow uses
upstream UniMatch resize geometry, not padding. The GMFlow-versus-RAFT-small comparison uses paired
half-crossing analysis values with explicit left-boundary/right-censored sweep conventions;
CoTracker retention requires gain at least 0.90 at both the
0.04 m and 0.06 m displacement levels on at least 18 of 20 seeds on v2, with abstentions as
failures; the Farneback replication is retained only as ±1 px equivalence against the
hash-pinned published Farneback seed distribution, never proof of equality. Floor separation is matched estimator-minus-
background-lock gain at fixed high-displacement cases, not the missingness-biased `floor_gain`.
CoTracker visibility, finite-track and 1/2/4/8/16 px δ-accuracy metrics, fail-closed asset
hash/revision/licence-attestation governance, canonical container/thread/deterministic/probe
provenance, a recursive tracked-seed scan, a 12 h/20 GiB/1.5 GiB serial invalidation budget,
atomic complete publication, scorer negative controls, and instrument-only nonclaims are fixed
before freeze.

**Licence boundary.** CoTracker3's CC-BY-NC-4.0 status, attribution/no-redistribution duties,
and the lack of an explicit licence grant for the separately hosted GMFlow checkpoint bytes are
not resolved by this entry. They remain explicit owner/legal blockers. Nothing here authorizes
fetching, running, redistribution, release attachment, or commercial use.

**What is not claimed.** No tag, release, seed creation, external download, inference,
measurement, outcome row, resume semantics in practice, legal determination, exposure evidence,
or static-camera validation exists here. `results/flow_gain_prior_methods.json` remains absent.
The boundary-censoring rules are exact sweep-resolution analysis conventions,
not claims that a censored crossing was observed. The recursive seed scan is a tripwire, not
proof that no operator has seen a seed.

**Reverses if:** the maintainer rejects or materially amends the corrected registration before
the owner-authorized freeze; then this preparation is superseded with D109-D111 and no
measurement inherits authority from any of those entries. After the owner-authorized freeze it
does not reverse: configuration changes become a new registered comparison, and missing assets,
licence refusal, CPU infeasibility or runtime failure are limitations rather than facts to
repair post hoc.

## D125 — Prefreeze comparator correction: coherent v2 truth, strict artifact audit, exact scan ontology, and honest attempt enforcement

2026-12-11. **Correction before maintainer merge, owner freeze, external comparator execution,
any download of GMFlow or CoTracker weights in this lane, any model inference, or any rendering
of seeds 1000--1019. No measurement artifact, outcome row, seed spend, external asset, network
acquisition, tag, release or publication is created by this entry or its implementation.**
This entry responds to the independent rejection of exact head
`71f6ddbb4c7f88dce5e9027e073a306bd26c0377` and is intentionally written before the corrected
implementation in the reconstructed local commit order. Because the rejected branch was local
and unpushed and no measurement exists, that reconstruction is transparent audit hygiene, not a
claim about the original wall-clock authorship order.

**What is fixed before correction implementation.** The oracle ceiling validates finiteness
only over the scored support while consuming exact unaltered truth; deliberate invalid-fisheye
ray NaNs outside that support are neither scored nor repaired. v2 rendering, depth/truth and
the scoring mask are one continuous physical-rectangle geometry model, with exact edge-category
agreement tested on development seeds. CoTracker's registered two-frame output contract is
exact `(2, 400, 2)` tracks and `(2, 400)` visibility; extra frames are infrastructure failure,
never truncatable data. The recursive seed-scan ontology is exact and broad: any lowercase ASCII
object key containing `seed`. The comparator replication rule uses only observed interpolated crossings; left-boundary and
right-censored analysis values never enter the Farneback replication equivalence test as crossings. The artifact audit must bind row
identity/order/required fields/gain-abstention shape, exact control rows, all renderer
comparisons and decisions recomputed from rows, exact canonical runtime/thread/deterministic
values, exact probe schemas/hashes, recursive scan ontology/manifests, and explicit geometry
provenance.

**Failed-attempt boundary.** Existing outcome-path refusal and atomic completion writing are
mechanical. A local machine cannot durably prove that a failed process never began inference:
operator-controlled files, refs or processes can be deleted or altered. The post-inference
no-retry bar is therefore owner-governance enforcement, explicitly not a machine-enforced
tamper-proof guarantee. The artifact checker must reject wording or fields that overclaim it.

**What is not claimed.** No oracle/control integration test is a measurement artifact or heldout
evidence; development seeds 0--19 only are used and nothing is written under `results/`. No legal
blocker is resolved. No arbitrary-host byte equality, real-video validity, exposure evidence,
worker/factory measurement, or permission to run is created. `results/flow_gain_prior_methods.json`
remains absent.

**Reverses if:** the maintainer rejects or materially amends this correction before the
owner-authorized freeze, in which case the comparator remains unrun and the correction is
superseded by a new dated entry. After the owner-authorized freeze it does not reverse:
geometry, scan, output-shape, replication-equivalence, audit or enforcement changes are a new registered comparison,
not a repair of this one.


## D126 — Prefreeze Ego4D harness hardening: local governance-evidence binding and offline negative controls only

2026-12-11. **Pre-outcome engineering governance before any real Ego4D licence-acceptance
attestation, registered control sample, credential use, licensed frame access, control-side
measurement artifact, exposure outcome, or NC-dc verdict exists in this lane. No frozen
pre-registration text, registered threshold, control-corpus choice, sample size, sample seed,
sample member, label-source decision, factory-side admissibility rule, measurement artifact,
or protected evidence is edited, created, regenerated, or overwritten by this entry or its
implementation.**

**What is fixed.** D122's preparation harness is hardened before use. A registered manifest
still cannot be created by the harness, and the licence attestation still cannot prove the
external legal act. In addition, preflight now requires explicit local paths to the owner-held
registration-evidence file and licence-evidence file whose hashes are already stated in those
two governance objects. It verifies non-empty local file bytes against both hashes before any
media bytes are read. This is a consistency binding only: it prevents a bare self-asserted hex
string from unlocking local media, but it does not prove the content, authority, legality, or
authenticity of either external act. Evidence file contents are never copied into the work
order. The harness accepts no credential argument, credential environment input, remote media
location, downloader, decoder, detector, labeller, scorer, aggregator, or verdict writer.

The committed files under `tests/fixtures/ego4d_prefreeze/` are synthetic offline fixtures:
invented text bytes and metadata only. Their `D999` marker is a parser fixture, not a decision;
their evidence files record no real owner action; their media bytes are not video and not
Ego4D. Tests use them to prove the adapter writes only an unregistered candidate, manifest
validation is schema-only, network entry points are absent and unused, evidence mismatch or
unregistered/unaccepted governance stops before media verification, protected result paths are
refused, and a successful preflight remains a local work order rather than measurement.

**What is not claimed or authorized.** No real licence acceptance, registration evidence,
sample registration, frame download, frame decode, corpus access, control-side measurement,
exposure evidence, verdict, credential possession, or permission to run exists here. The
harness remains preparation machinery under D122, and NC-dc remains untested until the
registered governance and measurement sequence in the pre-registration and issue #1 is
completed by the owner-authorized path.

**Reverses if:** a later dated entry written before the first real licensed media access or
control-side output governed by this hardening changes these evidence-binding gates with exact
disclosure; or the Ego4D control sample and measurement protocol are registered under a
superseding dated entry. A weakening of these gates may not be applied retroactively to any
output produced under them.

## D127 — Stakes arithmetic completed from the issue-fixed opened-source record, with direct BLS access still disclosed

2026-12-11. **Post hoc arithmetic over committed synthetic-instrument inputs; no registered
claim changes and no corpus, pilot, human-label, money-pricing, external-review or
external-adoption outcome is created.** No frozen pre-registration text, measurement input,
paper macro or generated paper value is edited by this entry or its implementation.

D102, D105 and D106 remain append-only history. They correctly record that direct BLS access
from this machine returned HTTP 403 and that the days-away computation was therefore blocked
in those lanes. D123's statement that the artifact remained blocked was true when written and
is superseded only as to stakes completion; every other static consistency rule in D123 stays
in force. Issue #17's source table is the governing opened-source record for this
arithmetic lane: it carries the BLS median of 28 days away, the exact quoted passage, the
opening date 2026-12-09 and the `[V]` tag. `results/stakes_sources.json` copies that metadata
and preserves the earlier HTTP 403 probes as access history. During implementation the exact
quoted passage was also opened in a public Internet Archive capture of the primary BLS page,
whose capture timestamp, archive digest and byte hash the source record carries. Direct `bls.gov` access
from this machine still returns HTTP 403, so this is archived primary-copy verification rather
than a successful direct BLS refetch. It is not a fresh literature review, secondary
substitution, or invented verification.

On that explicitly recorded provenance basis, `scripts/stakes.py` now writes `results/stakes.json` as a complete
arithmetic artifact. For each of the three synthetic speed rows it propagates the unrounded
HAL loss through `E(delta) = 10 * r * (HR^delta - 1)`, reports the cohort hazard-ratio
interval and the renderer seed interval side by side without combining them, and multiplies
only the resulting case count by the median days-away figure for cases that lose time. The
unadjusted HAL-only hazard ratio is primary because a reader acting on video HAL has no force
reading; the force-adjusted ratio is sensitivity arithmetic beside it, never evidence that
force was observed. Peak force remains absent, no action-limit or TLV category is priced, the
over-read direction is named but not priced because no committed review-cost figure exists,
and the mandatory negative interval sentence remains in the README. The top synthetic row is
labelled extrapolation; no row is a corpus measurement or a measured job distribution.

**Reverses if a pooled cohort with video-rated HAL gives an exposure-response this replaces.**
It also reverts to the D105 blocked-partial state if the owner or maintainer rejects the
issue-fixed BLS source record as sufficient `[V]` provenance; a later opened primary source
with different metadata replaces the corresponding input only through a new dated entry.

## D128 — R6 corrects static-camera knee invariance, and the duty-cycle reading is stated only as an unvalidated proxy hypothesis

2026-12-11. **Post hoc documentation and gate correction. No frozen protocol, contract,
result artifact, measurement input or measurement outcome is edited; no corpus frame, pilot
value, human label, expert review, external hosted write or new measurement is created.**

D079's matched moving-hand, static-camera arm in `results/flow_gain_v2.json` refuted the v1
statement that the gain-crossing location was invariant when camera ego-motion was removed:
every estimator's measured half-crossing moved earlier. Two in-repo surfaces nevertheless
continued to state the refuted claim as if it stood: the honest-limits paragraph of
`writing/flow-is-not-hand-speed.md` and the harness comment in
`src/cyclegraph/signal/gain.py`. `docs/RETRACTIONS.md` R6 now records the exact published
wordings, the true narrower result, what still stands, and what is not established. Those
surfaces are corrected in place without erasing the record: the exact withdrawn sentences
remain in R6, and the essay's dated correction names R6. The correction does not deny or
re-run the static-camera measurement.

The README's flat identification of the vendor's active-manipulation signal with duty cycle
is replaced by an explicitly unvalidated proxy hypothesis. This is wording alignment with
`docs/RED-TEAM.md` A3, not construct validation: visible manipulation and TLV exertion remain
unproven as the same construct, force remains unobserved, idle grip remains a named failure
case, and A3 remains open and fatal. No occupational-health validation claim is added. The
same hypothesis wording replaces the flat claim in `AGENTS.md` and `llms.txt`; the in-tree
Space source now counts six retractions and names R6. Those source edits are not hosted
writes.

`RETRACTED-PHRASES.txt` now carries the exact R6 wordings; the withdrawal marker and the
decision indexer recognise R6; regression tests require every retraction family in the list,
check the new published phrases, and fail if the refuted invariance wording returns to the
corrected essay or harness source. The Hugging Face export's deliberate retraction count is
updated so its generated correction banner counts six retractions, and the read-only hosted-copy
checker treats pre-R6 hosted correction banners as stale rather than passing. The generated
decision index is refreshed by its canonical script. The paper source was scanned; it already
records the static-camera refutation, so no paper bytes are changed by this correction.

The hosted Zenodo deposit, Hugging Face dataset card and Space are not written here. They
remain stale external blockers until owner-authorized republication and read-back verification;
the in-tree correction must not be described as a hosted correction. The deposited v2.0 PDF
remains fixed history.

**Reverses if:** a defect is found in D079's static-camera artifact or producer, in which case
R6 and every dependent wording correction are revisited under a new dated entry; or the owner
or maintainer rejects this documentation correction before merge, in which case it is
superseded without altering D079's recorded result. A later external hosted correction does not
reverse this entry; it only retires the stale-hosted-blocker disclosure after read-back evidence.

## D129 — Prefreeze comparator output-object algebra: exact plain arrays, one validation/scoring representation, and fail-closed auxiliary evidence

2026-12-12. **Prefreeze comparator-harness decision made before any implementation in this
redesign line and before any comparator measurement exists.** No frozen pre-registration text,
`CONTRACTS.md`, result artifact, measurement input, seed, upstream asset, paper source, or
measurement outcome is edited or created. This is a synthetic-fixture output-contract design
decision for issue #18, not a measurement amendment and not evidence about any comparator.

The comparator output contract is an object algebra, not a collection of local repairs. At the
central harness boundary, dense-flow evidence returned by a comparator is admissible only as an
exact plain `numpy.ndarray`: the object identity test is `type(value) is numpy.ndarray`, not
`isinstance`. The exact object must then have the registered dense shape `(H, W, 2)`, exact
`float32` dtype, and finite values. Every ndarray subclass is outside the contract, including
`numpy.ma.MaskedArray`, `numpy.memmap`, `numpy.matrix`, user subclasses, hostile subclasses,
and subclasses that are otherwise convertible through `__array__`. Foreign objects exposing
`__array__`, torch-like objects, lists, scalar values, object arrays, structured arrays, and
other non-plain representations are likewise rejected. The rejection is a typed comparator
output-validation failure counted in that comparator's row; it occurs before any mask-aware
operation, dtype readback beyond exact-type admission, scoring indexing, arithmetic, or
serialization. Missing data are never implicitly zero.

Validation and scoring share one representation. There is no mask-aware `numpy.isfinite` on a
masked object followed by base-data stripping, and there is no `numpy.asarray` conversion after
validation that can strip an abstraction. The object validated is the object whose registered
support is scored. Finite-only validation therefore means the actual scored buffer. A
comparator output carrying NaN or Infinity anywhere in its dense buffer is invalid for every
comparator and floor other than the one exact-oracle exception below; hidden, masked, missing,
or repairable values do not exist in this algebra.

The sole scored-support exception is preserved only for `type(estimator) is OracleFields`, the
harness-owned exact oracle ceiling. For that exact type only, renderer invalid-ray NaN absence
markers outside the scored support may remain unread while every position inside the scored
support is finite; Infinity remains invalid everywhere. The exception is not inherited by
oracle subclasses and never applies to comparator arms, zero-motion/background-lock floors,
track adapters, or output objects merely shaped like oracle output. Harness-owned input,
truth, renderer, scorer, provenance, licence, budget, execution-audit, artifact-integrity and
write-once violations remain harness-invalid and invalidate the run or artifact admission;
they are never comparator outcomes.

CoTracker auxiliary evidence follows the same algebra. Query, track, and visibility arrays
must be exact plain arrays at the central boundary after explicit adapter conversion from the
foreign runtime representation. The adapter may convert numeric dtype by an explicit NumPy
copying operation only after exact plain-array admission; it may not use an
abstraction-stripping conversion to smuggle a subclass or foreign object through. Central
inspection rejects or fails closed on non-plain arrays, malformed shapes, non-floating track
dtype, non-exact Boolean visibility, object/structured arrays, and conversion objects.
Visibility is exact Boolean semantics, never nonzero casting. Track endpoint reductions are
computed in float64 over the numerically reducible support; count zero is explicit absence,
never NaN, Infinity, or zero-imputed success. Auxiliary metric exceptions are contained as
typed comparator failures when they depend on comparator output, while harness-owned truth and
mask defects remain run-invalidating.

The implementation must also preserve the positive prefreeze protections established by the
terminal evidence line without importing its rejected masked-output semantics: float64
overflow-aware vector norms and finite reductions; strict finite JSON rows or typed counted
failures; exception containment for output-dependent validation and scoring; defensive input
copies plus canonical input integrity checks; exact freeze/provenance/license/audit surfaces;
write-once outcome admission; and CMP-H1/CMP-H2/CMP-H3 namespace separation from the pilot
H1/H2 family. Ordinary finite controls, extreme finite numeric values, hostile subclasses,
masked arrays at every support position, memmap/matrix subclasses, foreign conversion objects,
malformed auxiliary arrays, provenance/license regressions, input isolation, and write-once
behavior are synthetic regression fixtures, not measurements.

**Reverses if:** a later dated prefreeze decision written before the registered held-out
measurement replaces this object algebra with an explicitly registered richer missing-data
representation and exact adapter semantics; or the owner/maintainer rejects this prefreeze
redesign before merge or freeze, in which case no measurement may cite it. A weakening after
any output governed by this algebra exists may not be applied retroactively.


## D130 — Pre-execution governance for the issue-16 synthetic-headline regeneration audit

2026-12-12. **Pre-execution reproduction governance, written before the owner-authorized
synthetic regeneration in this lane starts and before its outcome is inspected.** No frozen
pre-registration text, registered claim, measurement value, seed, protected artifact byte,
paper number, comparator outcome, corpus object or external asset is edited or created by
this entry. It does not reopen or weaken D112 through D121.

**Packaging-rule correction boundary.** D112 is the packaging correction already in force:
the broader rule earlier attributed to D022 is superseded, while D022's actual code boundary
stands. Model runtimes remain outside `src/cyclegraph/`; the script-only RAFT runtime is
declared in the `flow` extra as `torch==2.15.0` and `torchvision==0.29.2`, with Linux CPU
wheels locked and no CUDA runtime packages in `constraints.txt`. This lane makes no package,
version, index or runtime change. `requirements-flow.txt` remains a pointer, never a second
version source.

**Exact decision rule fixed before execution.** The one authorized regeneration is
`make reproduce`. It must measure the synthetic headline in an isolated tracked-tree copy:
Farneback seeds 0 through 19 and RAFT-small seeds 0 through 9 plus published seed 11,
invoked through `--raft-seeds 10`; the carry-over `--raft-seeds 0` path is not reproduction
and is refused as evidence here. The byte lane passes only when the command exits zero and
every protected regenerated artifact equals the real committed artifact exactly in sha256
and byte length, with the real protected bytes unchanged before and after. Any nonzero exit,
missing output, mutation, extra byte, or differing scalar is a negative reproduction result.
Differing JSON cells must be enumerated exactly in the lane report. No tolerance is loosened,
no outcome byte is edited to force equality, and no comparison rule is changed in the same
change after the outcome is seen. A numerical mismatch requires a new dated post-outcome
entry before any claim or tolerance changes.

**Scope of the claim.** This exact byte rule is machine-class-scoped provenance under D119,
not arbitrary heterogeneous-host byte reproduction. The original issue-16 demand for a green
byte-for-byte reproduce job on both Ubuntu and macOS is not implemented as stated because
D115 and D119 falsify that claim for this stack, and the hosted lane is instead independent
semantic numerical replication under D119 through D121. The retirement of the `macos-14`
runner label is separately reflected in the validation matrix; no CI run is claimed by this
entry. This lane is synthetic regeneration only: no corpus, licensed media, external
measurement, secret, paid endpoint, training or new scientific inference is involved.

**Reverses if:** a later decision moves the RAFT arm out of the synthetic headline, replaces
the measured estimator, or registers fixed canonical hardware tightly enough to change the
machine-class byte-reproduction boundary. It also reverses if the owner or maintainer rejects
this pre-execution governance before merge, in which case no result from this lane may cite
it. A reproduction failure does not reverse the exactness rule; it is evidence to record and
investigate.


## D131 — Pre-repair input custody and execution-audit governance for issue-16 reproduction machinery

2026-12-12. **Pre-repair reproduction governance, written before corrected custody
implementation bytes or any corrected full regeneration outcome are admitted.** No frozen
pre-registration text, registered claim, measurement value, seed, protected artifact byte,
paper number, comparator outcome, corpus object or external asset is edited or created by this
entry. It does not reopen or weaken D112 through D121 or D130, and it does not accuse any prior
lane of fabrication.

**Input custody rule.** Reproduction input means immutable committed bytes, not editable
working-tree bytes. The byte and semantic reproduction drivers must refuse before measurement
when the non-ignored source tree is not exactly `HEAD`, including any dirty tracked file,
staged change, relevant untracked input, unmerged state, unreadable status, or other git status
anomaly. The isolated measurement workspace must be constructed from immutable `HEAD` bytes
through an audited extraction such as `git archive HEAD`, never by copying editable
working-tree source. Container wrappers should make the same refusal before spending even an
image build where feasible. A failure of this custody rule is harness-invalid reproduction
evidence, not a numerical mismatch and not a reproduction pass.

**Execution audit rule.** A governed full-run byte-equality claim requires preserved raw
stdout/stderr logs or an equivalently auditable machine-readable execution record binding the
input revision and input-manifest custody, command exit codes, protected before/after
fingerprints, log hashes and byte lengths, durations, verdict, and machine-class scope. Such a
record remains implementation-generated execution evidence unless independently controlled or
inspected; targeted regeneration of individual cells is not full-grid evidence. No arbitrary
heterogeneous-host, macOS, scientific, exposure, or corpus claim follows from a byte pass.

**Cheap checkpoint preflight.** When the pinned RAFT checkpoint is already present in the
local torch cache, its sha256 must be compared with the committed artifact before the sweep. A
mismatch is a cheap pre-measurement refusal. An absent cache entry remains the governed
first-run download case; the measurement still hashes the exact checkpoint actually loaded.

**Evidentiary treatment of prior machinery.** A full equality pass produced while the driver
copied editable working-tree bytes and refused only protected-output dirt may be described as
implementation-reported and corroborating, but it is not independently auditable governed
full-run evidence unless its raw execution evidence independently satisfies this entry. This
entry changes no measurement artifact, tolerance, seed, scientific comparison, or claim.

**Reverses if:** the owner or maintainer rejects this pre-repair governance before merge, in
which case no corrected run may cite it; or a later dated pre-execution decision replaces this
custody and audit contract with a stronger explicit input provenance boundary before any run
governed here. A reproduction failure does not reverse the exactness or custody rules; it is
evidence to record and investigate.

## D138 — Synthetic VISOR alignment-power machinery and an unmade owner disposition choice

2026-12-12. **Post hoc machinery and decision support only.** `docs/PRE-REGISTRATION.md` is
not edited; no registered claim changes status; NC-f, NC-dc and H1a stay `UNTESTED`. This
entry fixes the smallest complete synthetic contract for issue #39 before relying on its
output. It does not rerun VISOR, open a VISOR record, repair terminal evidence, mutate
`results/visor_manual_reference.json`, accept a licence, measure the corpus, or record an
owner decision.

**Why.** D096's terminal manual-reference artifact is terminal because the alignment rule
fixed in D094 did not pass, and D096 also recorded that the rule had almost no resolution.
The post hoc graded diagnostic cannot restore the withheld words. The owner still has to rule
whether a corrected protocol would be machinery repair on already-opened records or a new
measurement requiring non-overlapping data. That ruling needs machinery evidence about the
corrected gate's resolution, but it must not become a disguised rerun or a pre-decided owner
answer.

**The frozen synthetic contract.** `src/cyclegraph/signal/visor_alignment_power.py` is the
pure simulator; `scripts/measure_visor_alignment_power.py` is its deterministic producer;
`results/visor_alignment_power.json` is the serialized sensitivity surface. The model is an
explicitly synthetic hierarchy: square support geometry, lognormal within-participant and
participant-scale frame motion, uniform direction, Gaussian detector-position error, an
irreducible paired-overlap noise floor, and participant-ratio power calculations for the
corrected gate D096 described. Negative alignment errors are symmetric by construction in
this isotropic abstraction and are not separately simulated. Equal-magnitude positive and
negative candidate shifts share geometric-overlap realizations apart from shift-specific
paired noise, so they are more correlated than real video; the artifact carries that
limitation in its fixed contract. The scenario grids, exact seeds,
participant and hand grids, bootstrap-check settings and comparison lines are the values
serialized in the artifact's `fixed_contract`; they are spanning machinery values, not fits
to VISOR and not empirical estimates. Exact positive, negative, unresolved and geometric
fixtures are embedded in the artifact and exercised in `tests/test_visor_alignment_power.py`.

**What the artifact estimates.** It reports resolution sensitivity for the corrected gate
across the frozen alignment-error distributions, including participant-count and
hands-per-participant sensitivity; false-pass and detection behaviour for synthetic one- and
two-frame alignment errors; geometry degradation as a function of frame mismatch; and a
separate stationary two-state contact-persistence ceiling. Power is reported as conservative
bounds rather than an invented point value, with a small deterministic direct-bootstrap check
beside the asymptotic bounds. The contact chain isolates temporal disagreement only. It does
not identify the signed share error H1a compares, and the artifact says so.

**Limitations that are part of the design.** The square-box model is not VISOR geometry.
Independent detector jitter can create temporal contrast even when hand motion is slow, so a
pass under this model is not proof of hand-motion resolution in real video. The noise floor is
a chosen synthetic floor, not a measured property. The asymptotic bounds are not a substitute
for the future protocol's exact participant bootstrap. The terminal artifact is not an input:
`reads_terminal_visor_artifact` is false. Nothing here shows that the corrected gate passed,
would pass on VISOR, or should be applied to already-opened records.

**Proposed owner-decision text, left unmade.** `docs/VISOR-CORRECTED-PROTOCOL-DISPOSITION.md`
carries symmetric proposed text for the two branches. Under **machinery repair**, the owner
would explicitly accept the consequence that the repair was formulated after the terminal
outcome and diagnostic were seen, keep the terminal artifact byte-stable, and decide whether
any custody-preserved recomputation of already-opened records is authorized. Under **new
measurement**, the terminal artifact remains terminal forever, its withheld words are never
rehabilitated, and a corrected protocol may be used only on non-overlapping manual-reference
data under a protocol fixed before access. The document ends with the choice unmade. Any use
of this lane as if the owner had chosen a branch is fabrication.

**Negative controls.** The producer refuses `results/visor_manual_reference.json` as an
output before doing any simulation work. Tests cover malformed and hostile intervals,
non-finite arrays, incomplete shift sets, invalid contact chains, duplicate hand grids,
protected-output refusal, exact deterministic regeneration, and the requirement that the
artifact contain no participant/video-shaped identifier or claim-status change.

**Reverses if:** a defect is shown in the simulator's deterministic contract, producer or
tests, in which case the artifact is withdrawn or regenerated under a new dated entry; or the
owner rules that even synthetic decision support was inappropriate because it risks making
the machinery-repair branch appear pre-decided, in which case the artifact is withdrawn as
decision support and the owner-disposition question proceeds without it; or the owner later
chooses one of the two disposition branches, in which case that later ruling supersedes only
the unmade status here and never rewrites this entry or the terminal VISOR artifact.


## D134 — Post-PR41 reproduction custody hardening binds object identity, machine identity, and derived-output admission

2026-12-12. **Post hoc evidence-custody machinery correction. No frozen pre-registration text,
protocol estimand, comparator algebra, measurement input, historical result artifact, measured
value, corpus frame, licence state, human label, hosted external copy or scientific claim is
edited or created.** This entry strengthens the synthetic reproduction machinery governed by
D130 and D131; it is not a new measurement execution record and claims no corrected-driver
end-to-end numerical lane execution.

D131 closed editable-working-tree copying as an input lane but left four custody residuals.
First, `git archive HEAD` was not yet bound to replacement-ref-disabled commit/tree/blob object
identity, nor were archive transformations such as export-ignore or export-subst refused by
object verification. Second, the byte execution record and semantic report did not carry a
complete explicit source/image/canonical-environment identity family. Third, direct measurement
and figure writers whose historical defaults name protected reference artifacts could still
overwrite those artifacts outside the isolated regeneration boundary. Fourth, derived reports
and evidence objects were not uniformly write-once or refused when their operator-selected paths
aliased protected artifacts or tracked inputs.

The corrected rule is as follows. Git custody commands scrub ambient `GIT_*` selection and
configuration variables and disable replacement objects both in the environment and at the
command boundary. The extraction resolves the exact commit, tree and object format, enumerates
regular-file blob entries from that tree, and verifies every archive member's path, executable
class, byte length and re-computed git blob object id. Tar encoding permission bits are not
treated as committed identity because git stores only the executable class. Missing, extra,
duplicate, nonregular, unsafe, transformed or object-mismatched entries fail closed. The git
executable, object database, host tar/filesystem behavior and operator-controlled mounts remain
trusted machinery residuals; this is an accident/contamination boundary, not a hostile-operator
security boundary.

Both lane reports carry exact source commit/tree/object-format identity, sanitized host,
declared/local container-image and canonical numerical environment identity. Local image identity is machine-local custody provenance, not independent
proof of image construction or registry identity. No ambient environment mapping, hostname,
account, network identity, cloud instance identity, machine-id or secret-bearing state is
recorded. The semantic comparison contract is read from the immutable committed-input
extraction rather than reread from mutable checkout bytes after the clean-tree check.

Protected-output custody is centralized. Direct writers for the protected seeds, interval and
figure artifacts refuse exact, traversal, resolvable symlinked-parent, final-symlink and
existing-hard-link aliases of protected reference bytes unless a fresh random file-plus-
environment capability has been installed inside the reproduction driver's temporary isolated
tree. The capability is explicitly an accident/contamination boundary and not a security
boundary against a deliberate operator. Development regeneration uses explicit non-protected
outputs. Byte evidence directories must be outside the repository input tree; byte execution
records and semantic reports use no-replace write-once emission, refuse protected/tracked-input
aliases both before the lane and again at write time, and the semantic container wrapper uses a
fresh per-run report directory. A refusal report is still derived output and never becomes a
rewrite target for inputs or immutable evidence.

The pre-existing exactness contract is unchanged: seed sets, exact byte comparison, semantic
tolerances, protected historical bytes, the carry-over exclusion and the machine-class scope
are all unchanged. Focused synthetic negative controls cover archive transformation refusal,
blob identity binding, protected writer refusal, symlink/hard-link aliases, evidence/report
alias refusal, write-once behavior, contract extraction source and identity keys. No scientific,
corpus, exposure, comparator or arbitrary-host reproduction claim is created.

**Reverses if:** independent exact-head verification shows that mutable input bytes, archive
transformations, replacement objects or protected/tracked-output aliases still cross the
governed boundary, in which case the defective mechanism is repaired or the claim narrowed
under a new dated entry; or the owner/maintainer rejects this custody design before merge, in
which case it is superseded without effect on historical artifacts or measured values. A future
owner-approved stronger supply-chain or hardware boundary may supersede the mechanism but does
not reopen immutable historical evidence.

## D154 — Reproduction container wrappers preserve spaced Git-common-dir mount arguments

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
launch machinery only; it is not numerical evidence and does not alter any measured value.

Independent comparator-boundary verification exposed the general defect class first in the
comparator container runner: an optional linked-worktree Git-common-dir bind mount was packed
into a whitespace-expanded shell variable. The same launch idiom existed in the byte
reproduction and semantic replication wrappers. In an ordinary filesystem layout whose Git
common path contains spaces, Docker would receive truncated or unrelated argv words rather
than the intended read-only mount specification. The defect is launch portability/custody
machinery, not a silently altered numerical input: the byte lane still extracts and verifies
committed blob objects inside the container, and the failure was demonstrated only through
argv recording, with no image build, container execution or measurement.

The correction removes the packed shell variable from both wrappers. Each now calls one shell
function either with no extra argument or with the separate arguments `-v` and the exact
`$GIT_COMMON:$GIT_COMMON:ro` string, so shell positional-parameter expansion preserves spaces
inside that single volume specification. Regression fixtures create real linked worktrees
whose common directory path contains spaces, substitute an argv-only fake Docker executable,
and require the exact volume string to arrive as one argv word after a separate `-v` word.
Paths containing Docker volume-syntax delimiters, hostile hosts, malicious Docker executables
and post-launch mutation remain outside this correction.

**Reverses if:** a later dated pre-measurement decision replaces this argv construction with
a stronger exact mechanism; or the owner/maintainer rejects this machinery before merge, in
which case no reproduction evidence may cite it. A weakening after evidence governed by these
wrappers exists may not be applied retroactively.

## D132 — Prefreeze comparator custody closure: upstream visibility semantics, exact object binding, licence evidence, and parser hardening

2026-12-12. **Prefreeze engineering/evidence-custody decision before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

The static pinned-upstream CoTracker inspection is closed into the registration without
reopening D129. At CoTracker source commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, the registered adapter uses
`CoTrackerPredictor` with `offline=True`, `v2=False` and window length 60. The raw offline
model emits learned sigmoid visibility predictions (`cotracker3_offline.py` lines 204-216 and
233); the public predictor thresholds them at 0.9 and then forces query-frame visibility true
(`cotracker/predictor.py` lines 170-185). Registered queries all have frame index zero, so
frame-zero visibility is tautological and the two-frame conjunction is operationally the
frame-one thresholded prediction. Visibility is a predicted model bit, never independent
physical occlusion truth. The pinned source also uses 384×512 internal model resolution,
bilinear interpolation with `align_corners=True`, six refinement iterations, and an implicit
zero-frame 6×6 support grid stripped before return. Exact source blob identities are carried
in `COTRACKER_UPSTREAM_SEMANTICS`: predictor blob
`da7e7aba1c4ad988a111c2c81bb492de966a375e`, offline-model blob
`01990373612a7440ac6147acf5efd7f24e4dd5e2`, and online/base blob
`8748a4f7eb59b63e717914cc2d1b54af0ad891ae`. D129's exact plain-array shape/dtype/admission
and scoring rules are unchanged.

Comparator provenance is strengthened at object boundaries. Freeze-tag parsing is byte-level
and rejects duplicate headers and malformed/non-UTF8 headers, with Git's own peel of the exact
tag object cross-checked. The recursive seed scan reads blobs by exact object identity rather
than reparsed path expressions, uses strict UTF-8 duplicate-key-rejecting JSON parsing, treats
malformed tracked JSON as a fail-closed tripwire state, and artifact verification recomputes
the complete canonical enumeration so omissions, additions, duplicates, substituted object IDs
or content hashes cannot pass as a selective well-formed subset. This remains a tracked-result
tripwire, not proof that no operator ever saw a held-out seed.

Upstream source execution custody is strengthened without vendoring or redistribution:
porcelain cleanliness is no longer sufficient. Validation rejects skip-worktree,
assume-unchanged, unmerged, duplicate, symlink, submodule and non-regular tracked payloads and
recomputes every regular tracked file as its exact Git blob object before inference. This is a
pre-execution custody gate, not proof against all post-check host mutation.

The licence-attestation envelope is replaced pre-use by exact schema
`cyclegraph-comparator-licence-attestation-v2`: strict duplicate-free UTF-8 JSON, an exact key
set, valid ISO decision date, explicit registered outcome and measurement-only scope,
affirmative determinations, decision/attribution evidence sha256 bindings, and exact upstream
licence-evidence pins. Governed evidence constants bind the CoTracker source licence blob
`e395ca3e2cdebf48a6375a3c1022d10caabba7db`, the UniMatch source licence blob
`ba8baa58dafba728892f4ab0ffcdd097817b1786`, their byte sha256/length readbacks, the pinned
CoTracker Hugging Face model-card sha256/byte count, CoTracker README blob
`d7e05175054166c16aeaac5ddf937c5ffcc0f1b2`, UniMatch `MODEL_ZOO.md` blob
`0872cd5a59231d0cd66893313d5ccfd5179704ca`, and torchvision `raft.py` blob
`644adc2dc5c67c3517b697e2c0a3f0e273ea7277` with corresponding sha256/byte-count pins. The
attestation remains only evidence
that an owner/legal envelope was present. It does not prove legal permission, attribution
sufficiency, noncommercial scope, owner intent, or scientific validity.

RAFT-small comparator provenance now records the exact local checkpoint path, sha256 and byte
length verified before torchvision model construction, in addition to the existing
post-construction cache readback. No checkpoint bytes are downloaded in this lane.

The semantic reproduction contract is custody-pinned at sha256
`a19c07b93d365a918fbd0bea30684628b0950896166dc958d6eea05f96f42d4c`. Duplicate object keys are
rejected in contract and compared artifacts, duplicate rule patterns are rejected, overlapping
one-segment-star rule patterns are rejected rather than first-match shadowed, and any future
contract-byte change requires a dated pre-outcome decision delta together with the pin update.
This pin hardens custody of an already existing reproduction contract; it does not alter any
tolerance or retroactively change a reported reproduction outcome.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference corrects these source semantics, schema pins or custody gates with exact
machine-readable disclosure; or the owner/maintainer rejects this machinery before merge or
freeze, in which case no measurement may cite it. D129 may be superseded only under its own
clause and is not reopened here. A weakening after any output governed by these gates exists
may not be applied retroactively.

## D133 — Prefreeze custody correction: replace-object lookup and symlinked asset paths are fail-closed

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

Independent adversarial verification of D132 demonstrated a residual Git object-identity
substitution class: a local replace ref can cause ordinary `git cat-file` lookup of a committed
blob name to return replacement payload bytes while the scan still records the original object
name. That behavior would violate the exact binding between object name and payload bytes even
though the committed tree object itself is unchanged. The governed correction is that all
comparator freeze, seed-scan, object-type, object-content, revision-peel and source-asset Git
provenance reads use Git's disabled-replacement object view. The artifact seed-scan regression
fixture first demonstrates that ordinary replacement-following lookup observes a held-out-shaped
substitute payload, then requires the governed scanner and complete tree re-verification to read
and bind the original committed object bytes instead. Freeze-tag artifact verification now uses
the same strict byte-level tag parser as the measurement gate rather than a looser line parser.
Regular-file asset hashing also rejects symlinks at the caller-selected measurement-custody
boundary and every lexical component below it, not merely at the final filename, so a symlinked
`third_party` or checkpoint-cache parent cannot redirect the attestation or weight bytes to
substituted storage while preserving a regular-file final shape. Host-system ancestors above the
selected custody boundary remain environmental location facts rather than asset-custody proof.

This correction does not claim that disabling replace lookup proves the host object database is
immutable. Direct object-database mutation, graft or shallow state, ref mutation, and post-check
host mutation remain residuals requiring the external owner/maintainer governance and exact-head
independent verification boundaries already stated in D124-D132. It also does not alter the
D129 output algebra, comparator schema, scientific decision rules, asset pins, licence semantics,
semantic reproduction tolerances, or any historical result. No comparator output exists.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this object-database custody rule with a stronger exact mechanism;
or the owner/maintainer rejects this machinery before merge or freeze, in which case no
measurement may cite it. A weakening after any output governed by these gates exists may not be
applied retroactively.

## D143 — Prefreeze custody repair: ignored execution-visible payloads and seed-scan file selection close before any measurement

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

Independent adversarial exact-head verification of the D132/D133 lane demonstrated two
defects. First, merge-blocking: exact upstream source-byte binding did not bind the bytes
Python can execute, because porcelain untracked-file reporting honors ignore rules while the
import system does not. The verifier planted a cache-valid hostile bytecode payload under an
ignored `__pycache__` in a copy of the real pinned UniMatch tree, restored the exact tracked
source bytes and the cache-validation mtime, and observed source custody pass, porcelain
empty, and a fresh interpreter execute the hostile payload. Because the payload was planted
before validation, it was not covered by D133's post-check host-mutation residual. The
governed repair is that source custody no longer depends on ignore semantics: every
non-directory entry anywhere in the source tree — ignored or not — must be exactly a tracked
regular file already recomputed as its pinned blob object, symlinked directories are refused,
and only the top-level `.git` object-database storage entry is excluded. The upstream import
boundary additionally disables bytecode-cache writes, so the measurement itself never writes
execution-visible caches into the pinned trees (which would otherwise defeat later custody
re-validation) and no cache can exist to be read at validation time. The independent attack
was re-executed against this repair on a copy of the same pinned UniMatch clone: custody now
fails closed naming the exact payload path, while the hostile control still demonstrates the
substitution is exploitable when validation is bypassed. Mutation between validation and
import, direct object-database mutation, graft/shallow state, malicious host executables and
post-check host mutation remain residuals exactly as stated in D132/D133.

Second, the seed scan parsed only lowercase `*.json` filenames, so a tracked `results/` blob
such as `upper.JSON` was neither parsed nor recorded — an exact-registration mismatch with
the stated recursive tracked-result JSON scan. The governed repair widens the tripwire
without weakening it: every tracked blob under `results/` is enumerated and recorded with its
object identity, content hash and a JSON status, so no tracked file is invisible; strict
duplicate-rejecting JSON parsing is attempted on every blob rather than a filename-selected
subset, so case variants and JSON bytes under extensionless or other filenames are scanned; a
parse failure fails closed whenever the bytes are JSON-shaped by lowercase `.json` suffix or
by an opening brace/bracket, while empty or binary blobs that make no JSON claim are recorded
as non-JSON without seed scanning. The scan remains a tripwire, not proof of
non-contamination: strings, floats, booleans, nonseed keys, compressed payloads, deleted
files, notebooks, logs and operator memory remain outside it, and `docs/DESIGN-V2.md` now
states the exact file-selection ontology.

This correction does not alter the D129 output algebra, comparator schema, scientific
decision rules, asset pins, licence semantics, semantic reproduction tolerances, the freeze
rule, or any historical result. No comparator output exists.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces these custody or scan-selection rules with stronger exact
mechanisms; or the owner/maintainer rejects this machinery before merge or freeze, in which
case no measurement may cite it. A weakening after any output governed by these gates exists
may not be applied retroactively.

## D146 — Prefreeze execution custody uses an isolated exact-byte source copy, not the upstream checkout

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

Independent adversarial exact-head verification of D143 demonstrated that the ignored-payload
scan still was not a complete execution boundary. `os.walk` silently omitted the contents of
an execute-only `__pycache__` directory because no error handler or auditability rule existed;
Python does not need to list that directory to traverse it to a deterministic cache filename.
A pre-planted cache-valid hostile payload therefore remained invisible to validation, while a
fresh interpreter executed it from the upstream checkout. More generally, even a perfectly
audited source tree is only evidence at the instant it was scanned: the code that mattered was
still imported later from the mutable checkout.

The correction has two layers. First, payload enumeration now uses explicit audited directory
listing rather than silent `os.walk` omission. An unreadable or execute-only directory is a
custody failure, and symlinked entries remain outside custody. Second, and more importantly,
upstream execution no longer uses the upstream checkout as the import root. At model-load time
the harness revalidates the pinned commit/index/worktree byte binding, copies only tracked
regular files whose bytes recompute as their pinned Git blob objects, writes them into a fresh
private temporary tree, verifies exact post-write readback, purges preloaded same-name Python
modules, and imports from that copy. Untracked and ignored payloads — including every planted
`__pycache__` file — are not copied regardless of ignore rules or directory permissions. The
import boundary still suppresses bytecode-cache writes in the private copy. Regression fixtures
cover execute-only audit failure, isolation of the hostile ignored bytecode payload even under
a simulated scan miss, clean source execution from the copy, and replacement of preloaded
same-name module state.

This correction does not alter the D129 output algebra, comparator schema, scientific decision
rules, asset pins, licence semantics, semantic reproduction tolerances, the freeze rule, or any
historical result. No comparator output exists. Mutation of the private copy by the host after
readback, direct object-database mutation, graft/shallow state, malicious host executables and
hostile in-process harness mutation remain residuals; they are not scientific or licence
assumptions.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this execution-custody mechanism with a stronger exact mechanism;
or the owner/maintainer rejects this machinery before merge or freeze, in which case no
measurement may cite it. A weakening after any output governed by these gates exists may not be
applied retroactively.

## D147 — Prefreeze execution copy preserves mode class and uses one validated index snapshot

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

D146's isolated-copy repair still had two avoidable custody mismatches. First, every copied
file was written non-executable even when the pinned upstream index recorded mode `100755`;
the copy was byte-exact but not mode-class-exact, even though execute permission can affect
whether upstream payloads are directly executable. Second, validation read the Git index once
and the copy routine read it again, so a hostile host could substitute a different index in
the small window between the two reads while keeping the same pinned commit name. These are
machinery defects, not comparator outcomes.

The correction validates one consistent index/worktree snapshot and uses that same in-memory
snapshot for the extra-payload scan and custody copy. Every file copied into the private
execution tree is still recomputed as its pinned Git blob object before write and byte-compared
after readback; it is now also written executable (`0555`) only when the pinned index mode is
`100755`, otherwise non-executable (`0444`). The copy evidence records the tracked Git mode
per file. A regression fixture covers executable-mode preservation. These changes do not weaken
D146: untracked/ignored payloads are still never copied, execute-only directories still fail
enumeration, and preloaded same-name modules are still purged. Mutation of the private copy by
the host after readback, direct object-database mutation, graft/shallow state, malicious host
executables and hostile in-process harness mutation remain residuals; they are not scientific
or licence assumptions.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this execution-custody mechanism with a stronger exact mechanism;
or the owner/maintainer rejects this machinery before merge or freeze, in which case no
measurement may cite it. A weakening after any output governed by these gates exists may not be
applied retroactively.

## D148 — Pinned upstream execution bytes are bound to the commit tree, never the mutable index

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

Independent exact-head verification of D147 demonstrated a merge-blocking interposition:
the custody verifier compared worktree bytes with object IDs read from the mutable Git index,
but never bound those paths, modes or object IDs to the pinned commit tree. After a clean
validation, an attacker could copy bytes from an already-existing pinned-tree blob onto
`unimatch/unimatch.py` and stage that existing object under the module path. No object write,
ref change, object-count change or harness patch was needed. Worktree bytes then matched the
mutable staged index, so the private copy succeeded while falsely reporting the pinned commit;
an arbitrary staged payload variant executed under the upstream module name. This is machinery
evidence only and no comparator measurement occurred.

The correction removes the index as measurement authority. Custody enumerates regular-file
paths, modes and blob object IDs from the exact pinned commit tree in Git's disabled-replacement
object view. Every such path must exist as a regular worktree file, carry the same executable
or non-executable mode class, and recompute as that path's pinned blob object before copy.
A staged index entry can no longer make donor or arbitrary bytes admissible, and skip-worktree
or assume-unchanged flags cannot hide a substituted payload because the pinned-tree object
comparison still fails. Regression fixtures cover the hidden-payload case and the verifier's
existing-pinned-object impersonation; the independently supplied exploit script was rerun
against the repair and both scan and copy fail closed with no copied payload. The private-copy
write/readback, exact extra-payload scan, preloaded-module purge and bytecode-cache suppression
from D146/D147 remain in force.

Residuals remain hostile-host and platform boundaries: mutation of the private copy after
readback, direct object-database mutation, graft/shallow state, malicious Git executables,
hostile in-process harness mutation, cryptographic object collisions and platforms unable to
represent the pinned executable mode class. They are not scientific or licence assumptions.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this pinned-tree custody mechanism with a stronger exact
mechanism; or the owner/maintainer rejects this machinery before merge or freeze, in which case
no measurement may cite it. A weakening after any output governed by these gates exists may not
be applied retroactively.

## D150 — Comparator Git custody uses scrubbed child environments and one binding-mode constant

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

Independent exact-head verification of D148 demonstrated two remaining merge-blocking
machinery defects. First, the asset-manifest producer emitted the new pinned-commit-tree
binding wording while the post-run artifact checker still required the retired mutable-index
wording; the stale positive fixture masked the mismatch, so a valid postfreeze run would spend
inference and then fail admission before write. Second, comparator Git subprocesses inherited
ambient `GIT_*` configuration. Using only `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_0=core.fsmonitor`
and `GIT_CONFIG_VALUE_0=<hook>`, genuine Git executed an external hook in the exact status path;
the same injection executed at the real measurement entrypoint in a disposable tagged clone
before the run failed later for missing release evidence. No inference ran and no outcome row
was written.

The correction makes the worktree-object binding wording a single exported constant used by
the producer, checker and positive schema fixture, so the D148 mechanism cannot drift back into
a producer/checker mismatch without an explicit edit to that one contract. Every comparator
Git read in `scripts/comparator_assets.py` and `scripts/measure_flow_gain_prior_methods.py`
now receives a child environment with every ambient `GIT_*` variable removed; only
`GIT_OPTIONAL_LOCKS=0` and `GIT_NO_REPLACE_OBJECTS=1` are deliberately set, matching the
reproduction lane's custody boundary. The host-side comparator fetch and container-runner
scripts use the same scrubbed Git boundary for their own Git invocations. A regression fixture
installs an ambient fsmonitor hook through `GIT_CONFIG_*` and requires both source-status and
freeze-tag reads to leave it unexecuted. The canonical Docker invocation already did not
forward arbitrary host `GIT_*` variables into the measurement container; this correction closes
the direct-module and host-script paths rather than relying on that invocation detail.

This does not make Git execution safe on a hostile host. Malicious executables, direct
object-database mutation, graft/shallow boundary state, post-check mutation and hostile
in-process harness mutation remain explicit residuals. Scrubbing ambient configuration is a
custody boundary for ordinary inherited process state, not proof of independence, licence
permission, comparator performance, corpus validity or scientific effect.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this child-environment and contract-constant mechanism with a
stronger exact mechanism; or the owner/maintainer rejects this machinery before merge or
freeze, in which case no measurement may cite it. A weakening after any output governed by
these gates exists may not be applied retroactively.

## D152 — Comparator Git custody excludes ambient config files and fsmonitor execution

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

D150 removed ambient `GIT_*` process variables, but environment variables are not the only
ambient Git configuration channel. A user or system Git config can also set `core.fsmonitor`
to an executable hook. Because measurement custody uses genuine Git for read-only object and
status facts, inheriting `$HOME` or system configuration could execute that hook even when no
`GIT_CONFIG_*` variable is present. This is ordinary inherited process state, not a malicious
Git binary or direct object-database attack.

The correction makes comparator Git children explicitly neutralize that channel: system
config is disabled, the global config path is `/dev/null`, and every measurement Git command
carries command-line `core.fsmonitor=false` in addition to disabled replace objects. The
host-side fetch and container-runner Git invocations use the same boundary. Regression fixtures
cover both `GIT_CONFIG_*` injection and a `$HOME/.gitconfig` fsmonitor hook; neither may leave
an execution marker. Local repository configuration remains part of the host/object-database
trust boundary, but the demonstrated executable fsmonitor key is dominated by the explicit
command-line value. Malicious executables, direct object-database mutation, graft/shallow
state, post-check mutation and hostile in-process harness mutation remain residuals.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this Git configuration boundary with a stronger exact mechanism;
or the owner/maintainer rejects this machinery before merge or freeze, in which case no
measurement may cite it. A weakening after any output governed by these gates exists may not
be applied retroactively.

## D153 — Comparator container runner preserves spaced Git-common-dir mount arguments

2026-12-12. **Prefreeze engineering/evidence-custody correction before any comparator
measurement, freeze tag, checkpoint download, model inference, licence acceptance, endpoint
spend, corpus access or outcome row.** No frozen pre-registration text, historical result,
D129 output-admission/scoring algebra, tolerance, seed, asset byte, paper source or owner
decision is edited or created. `results/flow_gain_prior_methods.json` remains forbidden and
absent in this lane. This entry governs machinery only; it is not comparator performance
evidence and not a legal determination.

D152 closed ambient Git configuration execution, but independent exact-head verification
then demonstrated a separate container-runner defect. The runner intentionally supports a
linked worktree whose Git common directory is outside the mounted source root. It packed
that optional bind mount into a whitespace-expanded shell variable. When the ordinary common
path contained spaces, Docker received truncated or unrelated argv words rather than the
intended read-only mount specification. The defect was demonstrated with an argv recorder
only; no image build, container execution, asset download or measurement occurred.

The correction removes the packed shell variable entirely. The runner now calls one
`run_container` shell function either with no extra argument or with the two arguments
`-v` and the exact `$GIT_COMMON:$GIT_COMMON:ro` string. Shell positional-parameter expansion
preserves spaces inside that single volume specification. A regression fixture creates a
real linked worktree whose common directory path contains spaces, substitutes an argv-only
fake Docker executable, and requires the exact volume string to arrive as one argv word after
a separate `-v` word. The comparator remains prefreeze and unexecuted; this is launch-custody
portability machinery only. Paths containing Docker volume-syntax delimiters, hostile hosts,
malicious Docker executables and post-launch mutation remain outside this correction.

**Reverses if:** a later dated prefreeze decision written before the first registered held-out
comparator inference replaces this argv construction with a stronger exact mechanism; or the
owner/maintainer rejects this machinery before merge or freeze, in which case no measurement
may cite it. A weakening after any output governed by these gates exists may not be applied
retroactively.

## D135 — Synthetic label-source admissibility is separation-policy machinery, never independence proof or an H1a outcome

2026-12-12. **Pre-measurement machinery decision. No frozen pre-registration text,
measurement contract, result artifact, corpus input, pilot value, human label, comparator
outcome, licence representation, external hosted write, owner decision, or scientific outcome
is edited or created.** This entry governs only synthetic evidence-custody machinery.

H1a remains exactly the registered label-source agreement gate and arm selector. Nothing here
recomputes, narrows, satisfies, fails, or replaces it. D038's training lineage remains terminal
for the existing probe/judge pair under the independent-source reading: the manipulation head
was fitted on stored judge responses, so agreement on that line cannot be independent-source
agreement merely because inference, file custody, row order, or output directories are later
separated. No implementation in this lane repairs that pair.

The implemented `lsa/v0-synthetic` object family in `src/cyclegraph/lsa.py`, documented in
`docs/LABEL-SOURCE-ADMISSIBILITY.md`, is a separate schema family from the D129 comparator
output-object algebra and does not reuse comparator outcome rows, comparator-arm trust,
adapter trust, or masked-output semantics. It evaluates declared `AdmissibilityPolicy`,
`FrozenSamplePlan`, `SourceRoleDeclaration`, `FrozenInputManifest`, `DependencyLedger`,
`CustodyAttestation`, `ProductionRunManifest`, `LabelBatchManifest`, and canonical label-row
evidence. The strongest positive verdict is `SEPARATION_POLICY_SATISFIED` with proof class
`policy_conformance_not_independence`, `scientific_effect: none`,
`arm_selection_effect: none`, and `owner_decision_required: true`.

The machinery is fail-closed over exact bytes and declared lineage: recursive duplicate-key
rejection, strict UTF-8/canonical serialization, exact object-member and row order, strict
types, exact sample-plan coverage, object identity collision rejection, hash continuity,
dependency cycles, mutable frozen inputs, shared-input substitution, cross-lane reads, shared
custody, agreement feedback, and transitive teacher-response contamination are adversarially
tested in `tests/test_lsa_admissibility.py` using the deterministic synthetic fixture bundle
in `tests/fixtures/lsa/valid_separation/` generated by
`scripts/build_lsa_synthetic_fixtures.py`. Teacher-student rejection includes direct,
transformed/transitive, threshold-selected, reverse, and weights-only lineage. The verdict is
not a label file and cannot be consumed by `scripts/compare_label_sources.py` as one;
admissibility remains upstream of and separate from any future authorized comparison.

A positive verdict is not proof of statistical, semantic, causal, physical, or epistemic
independence. Undeclared copying, paraphrased teacher judgments, memory, shared pretraining,
construct non-equivalence, correlated errors, and self-attestation limits remain. The owner
decision between independent-source agreement and narrowed teacher-student substitution
semantics is unchanged and still required. Direct rubric gain is zero until that ruling and a
real authorized measurement path exist.

**Reverses if:** the owner or maintainer rejects this machinery before merge; a defect in its
parser, schema, dependency, custody, or fixture logic is demonstrated and corrected under a
new dated entry; or a future owner/scientific ruling redefines the admissibility question, in
which case this machinery is evaluated against that ruling rather than silently reinterpreted.
No future correction may retroactively convert `SEPARATION_POLICY_SATISFIED` into independence
proof, an H1a verdict, or arm selection.

## D139 — Dependency and verdict scans are iterative so hostile depth cannot crash admissibility evaluation

2026-12-12. **Machinery defect correction under D135. No frozen pre-registration text,
measurement contract, result artifact, corpus input, pilot value, human label, comparator
outcome, licence representation, external hosted write, owner decision, or scientific outcome
is edited or created.** H1a remains `UNTESTED`, and the owner decision about independent-source
versus teacher-student substitution semantics remains unchanged and required.

Independent adversarial verification demonstrated that D135's dependency-cycle detector used
recursive graph traversal. A schema-conformant synthetic dependency chain deeper than Python's
recursion ceiling could therefore terminate evaluation with an uncaught recursion error instead
of a verdict. That violated the lane's fail-closed evidence-custody contract even though no
scientific evidence or real label production was involved.

The correction replaces recursive dependency cycle detection with iterative white/grey/black
depth-first traversal and makes the verdict-overclaim tree scan iterative. The deterministic
synthetic fixture generator's complete files also now pass through the repository's atomic
single-file write boundary rather than direct path writes; regeneration remains allowed for
these synthetic fixtures and is byte-identical. Regression fixtures in
`tests/test_lsa_admissibility.py` now cover a schema-conformant synthetic candidate
dependency chain at 1,500 inserted artifacts through the real CLI, a same-depth cyclic chain
that must return `INADMISSIBLE_DEPENDENCY`, and a same-depth nested hostile verdict object for
the anti-overclaim scan. These fixtures remain synthetic machinery evidence only. They do not
make separation statistically independent, repair D038's terminal probe/judge training lineage,
compute agreement, select an arm, or alter any measured or terminal artifact.

**Reverses if:** the owner or maintainer rejects this defect correction before merge; a defect
in the iterative traversal or its regression fixtures is demonstrated and corrected under a new
dated entry; or a future governed schema revision replaces the dependency evidence model. No
reversal may retroactively convert `SEPARATION_POLICY_SATISFIED` into independence proof, an
H1a verdict, or arm selection.

## D155 — Reproduction drivers execute an audited exact-HEAD harness clone, not the mutable checkout

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
launch machinery only; it is not numerical evidence and does not alter any measured value.

D154 repaired whitespace splitting in the optional linked-worktree mount arguments, but the
deeper harness-custody boundary was still wrong: both container wrappers bind-mounted and
executed the source checkout in place. Python import machinery can execute ignored bytecode or
extension payload in that checkout before the driver's own clean-tree and immutable-extraction
checks run. `PYTHONDONTWRITEBYTECODE=1` suppresses writes but does not make an already planted
cache unreadable, so it is not an input-custody boundary. An untracked non-ignored payload is
also visible before the later status check if it shadows an import. The attack class is
ordinary filesystem state in an exact-byte tracked tree, not direct object-database mutation,
a malicious Git executable or post-check mutation.

The correction changes the launch boundary rather than only scanning harder. Each wrapper
resolves exact `HEAD`, creates a fresh temporary clone with `--no-local`, checks out that
commit detached, and runs a stdlib-only `scripts/audit_exact_worktree.py` main program before
container execution. The audit independently enumerates the commit tree and requires the
clone's file set, regular-file types, executable classes and recomputed Git blob object IDs to
match exactly; nested metadata, symlinks, missing files and every extra file fail closed. Only
that audited clone is mounted at `/work:ro`. The mutable checkout is never mounted as harness
code. Ambient Git variables, system/global config and fsmonitor execution are explicitly
neutralized in launcher Git children. Regression fixtures plant ignored bytecode in a real
linked source worktree, run the wrappers with an argv/filesystem-recording fake Docker
executable, and require the executed harness clone both to differ from the source checkout and
to omit the payload. No image build, container execution or measurement occurs in those tests.

This does not make a malicious launcher binary, dirty launcher shell text, direct object-database
mutation, hostile Docker daemon, post-check mutation or host compromise part of the claimed
boundary. It closes the narrower demonstrated class: ignored or untracked execution-visible
payload in the source checkout becoming harness code before the gates that would otherwise
detect it. The in-container reproduction driver still performs its own immutable committed-byte
extraction and exact protected-output comparison; that layer is additive rather than redundant.

**Reverses if:** a later dated pre-measurement decision replaces this harness isolation with a
stronger exact mechanism; or the owner/maintainer rejects this machinery before merge, in which
case no reproduction evidence may cite it. A weakening after evidence governed by these wrappers
exists may not be applied retroactively.

## D156 — Comparator launch executes an audited exact-HEAD harness clone, not the mutable checkout

2026-12-12. **Engineering/evidence-custody correction before the comparator freeze gate, any
comparator asset fetch, comparator inference, corpus access, licence acceptance, endpoint
spend or new scientific outcome.** No frozen pre-registration text, registration, schema,
seed, threshold, model semantics, historical result, artifact byte, paper source or owner
decision is edited or created. This entry governs only the launcher custody boundary; it is
not numerical evidence and does not permit a comparator outcome row.

D152 neutralized ambient Git configuration in measurement reads and D153 repaired whitespace
splitting in linked-worktree mount arguments, but the deeper harness-isolation boundary was
still wrong: `scripts/run_comparator_container.sh` bind-mounted the source checkout at
`/work` and executed harness imports from it. Ignored `__pycache__` bytecode or an extension
payload in that checkout can execute before the freeze, object-provenance, status and output-
protection gates run. `PYTHONDONTWRITEBYTECODE=1` suppresses writes but does not make an
already planted cache unreadable. A payload can therefore alter comparator registration or
custody behavior while the source tree remains exactly equal to committed bytes. The attack
class is ordinary filesystem state in an exact-byte tracked checkout, not direct object-
database mutation, a malicious Git executable or post-check mutation.

The correction changes the launch boundary rather than only scanning harder. The launcher
resolves exact `HEAD`, creates a fresh temporary clone with `--no-local`, checks out that
commit detached, and runs the stdlib-only exact-worktree audit before any harness Python is
executed in a container. The audit independently enumerates the commit tree and requires the
clone's file set, regular-file types, executable classes and recomputed Git blob object IDs
to match exactly; nested metadata, symlinks, missing files and every extra file fail closed.
Only that audited clone is mounted at `/work:ro`. The mutable source checkout is never mounted
as harness code. Comparator protected results remain overlaid at `/work/results` so the inner
status gate can still bind them, while the ignored harness payload cannot enter the clone. A
regression fixture plants ignored bytecode in a real linked source worktree, runs the launcher
with an argv/filesystem-recording fake Docker executable, and requires the executed harness
clone both to differ from the source checkout and to omit the payload. No image build,
container execution or comparator measurement occurs in that test.

This does not make a malicious launcher binary, dirty launcher shell text, direct object-
database mutation, hostile Docker daemon, post-check mutation or host compromise part of the
claimed boundary. It closes the narrower demonstrated class: ignored or untracked execution-
visible payload in the source checkout becoming harness code before the gates that would
otherwise detect it. It does not satisfy the comparator freeze gate, authorize any artifact
download or inference, or create an outcome-like row. Execution remains preparation-only and
must refuse before measurement until the exact registered freeze conditions independently
verified by the harness are satisfied.

**Reverses if:** a later dated pre-measurement decision replaces this harness isolation with a
stronger exact mechanism; or the owner/maintainer rejects this machinery before merge, in
which case no comparator preparation evidence may cite it. A weakening after evidence governed
by this wrapper exists may not be applied retroactively.

## D157 — Numerical images build only from the audited exact-HEAD harness clone

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
container construction only; it is not numerical evidence and does not alter any measured
value.

D155 moved harness execution into an audited exact-HEAD clone, but the launcher still built
the numerical image with the mutable source checkout as both Dockerfile path and build context.
That left a distinct substitution path before container execution: ignored or untracked payload
in the launcher checkout could enter image construction even though it could not enter the
later `/work` harness mount. The reproduction driver's immutable extraction did not repair that
boundary because it executes inside the already constructed image. The attack class is ordinary
filesystem state in an exact-byte tracked tree, not a malicious Docker daemon or host compromise.

The correction orders the boundary explicitly: resolve exact `HEAD`; clone and audit the
harness; then run `docker build` with `$HARNESS/Dockerfile.reproduce` as the Dockerfile and
`$HARNESS` as the complete build context. The mutable launcher checkout is no longer either
build input or executed harness tree. Structural tests require this clone/audit-before-build
ordering and reject a Dockerfile or build context rooted at the launcher checkout; the existing
argv/filesystem-recording fake-Docker regression continues to prove the executed clone omits
ignored payload without building an image or measuring anything.

This does not make the base-image registry response immutable beyond the already pinned digest,
a malicious Docker daemon, a dirty launcher shell or host compromise part of the claimed
boundary. It closes the narrower demonstrated class: mutable launcher-checkout payload becoming
numerical-image content before exact harness execution. The in-container reproduction driver
still performs immutable committed-byte extraction and exact protected-output comparison.

**Reverses if:** a later dated pre-measurement decision replaces this exact image-build custody
with a stronger exact mechanism; or the owner/maintainer rejects this machinery before merge,
in which case no reproduction evidence may cite it. A weakening after evidence governed by these
wrappers exists may not be applied retroactively.
## D158 — Comparator numerical images build only from the audited exact-HEAD harness clone

2026-12-12. **Engineering/evidence-custody correction before the comparator freeze gate, any
comparator asset fetch, comparator inference, corpus access, licence acceptance, endpoint
spend or new scientific outcome.** No frozen pre-registration text, registration, schema,
seed, threshold, model semantics, historical result, artifact byte, paper source or owner
decision is edited or created. This entry governs comparator container construction only; it
is not numerical evidence and does not permit a comparator outcome row.

D156 moved comparator harness execution into an audited exact-HEAD clone, but the launcher
still built the numerical image with the mutable source checkout as both Dockerfile path and
build context. That left a distinct substitution path before container execution: ignored or
untracked payload in the launcher checkout could enter image construction even though it could
not enter the later `/work` harness mount. The measurement's internal gates did not repair that
boundary because they execute inside the already constructed image. The attack class is
ordinary filesystem state in an exact-byte tracked checkout, not a malicious Docker daemon or
host compromise.

The correction orders the boundary explicitly: resolve exact `HEAD`; clone and audit the
harness; then run `docker build` with `$HARNESS/Dockerfile.reproduce` as the Dockerfile and
`$HARNESS` as the complete build context. The mutable launcher checkout is no longer either
build input or executed harness tree. Structural tests require this clone/audit-before-build
ordering and reject a Dockerfile or build context rooted at the launcher checkout; the existing
argv/filesystem-recording fake-Docker regression continues to prove the executed clone omits
ignored payload without building an image or measuring anything.

This does not make the base-image registry response immutable beyond the already pinned digest,
a malicious Docker daemon, a dirty launcher shell or host compromise part of the claimed
boundary. It closes the narrower demonstrated class: mutable launcher-checkout payload becoming
numerical-image content before exact harness execution. It does not satisfy the comparator
freeze gate, authorize any artifact download or inference, or create an outcome-like row.

**Reverses if:** a later dated pre-measurement decision replaces this exact image-build custody
with a stronger exact mechanism; or the owner/maintainer rejects this machinery before merge,
in which case no comparator preparation evidence may cite it. A weakening after evidence
governed by this wrapper exists may not be applied retroactively.
## D159 — Exact audit helpers execute as pinned blob bytes outside every mutable import path

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
launch machinery only; it is not numerical evidence and does not alter any measured value.

D155/D157 correctly moved the harness and numerical-image build inputs into audited exact-HEAD
clones, but the audit bootstrap itself was still executable-custody wrong. The wrappers invoked
`python3 "$ROOT/scripts/audit_exact_worktree.py"` directly from the mutable launcher checkout.
Python therefore put the mutable `scripts/` directory at the front of `sys.path` before any
audit logic ran. A sourceless legacy bytecode file shadowing a stdlib module beside the audit
helper could execute, execute pre-audit, alter audit behavior or otherwise contaminate the harness
while Git status stayed clean because `*.pyc` is ignored. Executing a script by path does not
use that script's own `__pycache__`; the defect is import-path custody for its imports, not
bytecode caching of the audit file itself. A dirty tracked audit helper is the same mutable-
launcher-code class and is not separately trusted.

The correction authenticates the bootstrap before executing it. Each wrapper reads the exact
`scripts/audit_exact_worktree.py` blob for the already resolved `HEAD` with sanitized
`git cat-file blob`, writes it into the fresh private harness parent directory, and executes it
with `python3 -I`. The executed helper's `sys.path[0]` is therefore the private harness parent,
not the mutable checkout's `scripts/` directory; isolated mode also ignores ambient Python
path/user-site inputs. Missing pinned audit bytes fail closed. The audit still independently
validates the cloned harness file set, regular-file types, executable classes and recomputed
Git blob object IDs before image construction or harness execution. Regression fixtures prove
the planted sourceless stdlib-shadowing bytecode is executable in an ordinary mutable-import
probe, then prove it neither executes nor enters the harness when the wrappers run; fake Docker
records argv/filesystem state and no image, container or measurement is created.

This does not make a malicious Python/Git binary, dirty launcher shell text, direct object-
database mutation, hostile Docker daemon, post-check mutation or host compromise part of the
claimed boundary. It closes the narrower demonstrated class: execution-visible payload in the
mutable launcher checkout becoming audit code or audit import code before exact-harness
verification. The in-container reproduction driver still performs immutable committed-byte
extraction and exact protected-output comparison.

**Reverses if:** a later dated pre-measurement decision replaces this bootstrap with a stronger
exact mechanism; or the owner/maintainer rejects this machinery before merge, in which case no
reproduction evidence may cite it. A weakening after evidence governed by these wrappers exists
may not be applied retroactively.
## D160 — Comparator audit bootstrap executes pinned blob bytes outside every mutable import path

2026-12-12. **Engineering/evidence-custody correction before the comparator freeze gate, any
comparator asset fetch, comparator inference, corpus access, licence acceptance, endpoint
spend or new scientific outcome.** No frozen pre-registration text, registration, schema,
seed, threshold, model semantics, historical result, artifact byte, paper source or owner
decision is edited or created. This entry governs comparator launch machinery only; it is not
numerical evidence and does not permit a comparator outcome row.

D156/D158 correctly moved the comparator harness and numerical-image build inputs into audited
exact-HEAD clones, but the audit bootstrap itself was still executable-custody wrong. The
launcher invoked the audit helper directly from the mutable launcher checkout. Python therefore
put the mutable `scripts/` directory at the front of `sys.path` before any audit logic ran. A
sourceless legacy bytecode file shadowing a stdlib module beside the audit helper could execute
pre-audit, alter audit behavior, inject execution-visible files into the harness or otherwise
contaminate it while Git status stayed clean because bytecode files are ignored. A dirty tracked
audit helper is the same mutable-launcher-code class and is not separately trusted.

The correction authenticates the bootstrap before executing it. The launcher reads the exact
`scripts/audit_exact_worktree.py` blob for the already resolved `HEAD` with sanitized
`git cat-file blob`, writes it into the fresh private harness parent directory, and executes it
with `python3 -I`. The executed helper's `sys.path[0]` is therefore the private harness parent,
not the mutable checkout's `scripts/` directory; isolated mode also ignores ambient Python
path/user-site inputs. Missing pinned audit bytes fail closed. The audit still independently
validates the cloned harness file set, regular-file types, executable classes and recomputed
Git blob object IDs before image construction or harness execution. A regression fixture proves
the planted sourceless stdlib-shadowing bytecode is executable in an ordinary mutable-import
probe, then proves it neither executes nor enters the harness when the launcher runs; fake
Docker records argv/filesystem state and no image, container or comparator measurement is
created.

This does not make a malicious Python/Git binary, dirty launcher shell text, direct object-
database mutation, hostile Docker daemon, post-check mutation or host compromise part of the
claimed boundary. It closes the narrower demonstrated class: execution-visible payload in the
mutable launcher checkout becoming comparator audit code or audit import code before exact-
harness verification. It does not satisfy the comparator freeze gate, authorize any artifact
download or inference, or create an outcome-like row.

**Reverses if:** a later dated pre-measurement decision replaces this bootstrap with a stronger
exact mechanism; or the owner/maintainer rejects this machinery before merge, in which case no
comparator preparation evidence may cite it. A weakening after evidence governed by this wrapper
exists may not be applied retroactively.
## D161 — Launcher-checkout dirt is non-input, never inspected by executable Git filter paths

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
launch machinery only; it is not numerical evidence and does not alter any measured value.

Earlier reproduction wrappers used host-side `git diff` and `git status` as a cheap clean-tree
preflight. That control was both redundant and unsafe as a custody boundary. Ordinary mutable
Git metadata can pair a local filter command with local info attributes; when a same-size dirty
file forces content comparison, even status/diff inspection executes that filter with launcher
privileges before the exact harness exists. Thus the preflight itself reopened the pre-gate
execution class it was meant to police. The exact input is the resolved `HEAD` commit, not the
mutable checkout. Dirty tracked bytes, staged bytes, ignored bytecode and untracked launcher
payload are non-input by construction once the harness is cloned and audited; inspecting them
with executable Git conversion paths adds risk and no evidence.

The correction removes those host-side worktree status/diff preflights entirely. The wrappers
still resolve exact `HEAD` with sanitized plumbing, clone it, extract the pinned audit helper
blob, execute that helper in isolated mode outside mutable import paths, audit the fresh harness,
build only from it, and mount only it. A same-size dirty tracked file with a live executable
filter/attribute control is included in the regression fixture: an ordinary status probe proves
the filter is armed, while the wrapper neither executes the filter nor admits the dirty bytes
into the harness. This changes operator-facing behavior deliberately: a dirty launcher checkout
no longer causes a preflight refusal because that checkout is not measurement input. The exact
input commit and image identity remain explicit in evidence, and the in-container driver's
immutable extraction/custody checks still run inside the audited harness.

The same repair hardens the audit helper itself. Directory enumeration errors now fail closed
rather than letting `os.walk` silently skip an unreadable directory, and child Git environments
are reduced to explicit process basics plus the Git safety overrides instead of inheriting
unrelated ambient loader or execution variables. These are fail-closed audit corrections only;
they do not broaden the claimed boundary to malicious binaries, dirty launcher shell text,
direct object-database mutation, a hostile Docker daemon, post-check mutation or host compromise.

**Reverses if:** a later dated pre-measurement decision implements a stronger safe operator
cleanliness check without executable mutable conversion paths; or the owner/maintainer rejects
this machinery before merge, in which case no reproduction evidence may cite it. A weakening
after evidence governed by these wrappers exists may not be applied retroactively.


## D164 — Numerical launches run the build's immutable image identity, not a mutable tag

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction and semantic-replication
launch machinery only; it is not numerical evidence and does not alter any measured value.

The exact-harness repair made committed source bytes explicit, but the container launch still
resolved the mutable image tag a second time. After `docker build`, the wrapper inspected the
tag and later passed the same tag to `docker run`. A concurrent launcher could retag that name
between build, identity capture and run, so the evidence could describe the image produced by
one build while the container executed another image under the same mutable name. That is an
operational race in custody, not a claim that Docker or the host is adversary-proof.

The correction keeps the stable tag only as a build/cache convenience while binding execution
to the build result itself. Each wrapper asks Docker to write the build's image ID to a private
harness-side `--iidfile`, reads that immutable image reference, inspects repository digests by
that ID, and passes the ID—not the tag—to `docker run`. The fake-Docker custody regression now
records the launched image reference and requires the immutable ID rather than the mutable tag.

This does not extend the boundary to a hostile Docker daemon, post-audit harness mutation,
host compromise or a malicious installed `docker` binary. It removes same-user accidental or
opportunistic tag substitution between the audited build and measured launch. Image identity
and repository digest fields remain operational evidence for the machine-class-scoped run.

**Reverses if:** a later dated pre-measurement decision replaces `--iidfile` plus immutable-ID
launch with a stronger build/launch identity mechanism; or the owner/maintainer rejects this
machinery before merge, in which case no reproduction evidence may cite it. A weakening after
evidence governed by these wrappers exists may not be applied retroactively.


## D165 — Comparator results custody refuses symbolic host overlays

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs the canonical comparator launch
wrapper only; it is not numerical evidence and does not alter any measured value.

The comparator wrapper mounts `results/` into `/work/results` so protected reference bytes
remain available and the write-once outcome path has a stable custody destination. A symbolic
`results/` link would make Docker resolve the bind source outside the checked repository before
the in-container status, protected-hash and outcome-admission checks run, turning an ordinary
launcher-checkout edge into an arbitrary host-directory overlay. The prior guard only created
the path when absent; it did not reject an existing symbolic alias.

The wrapper now refuses a symbolic `results/` before creating or mounting it, and re-checks
that the path remains a regular directory immediately before launch. The regression fixture
proves a directory symlink exits with refusal status before Docker is invoked. This does not
claim protection against a post-check same-user race, a hostile Docker daemon, host compromise
or direct mount namespace manipulation; it closes the ordinary symbolic-overlay path.

**Reverses if:** a later dated pre-measurement decision replaces this with a stronger exact
results-overlay construction, such as copying pinned result bytes into a private custody
directory and write-once admission back; or the owner/maintainer rejects this machinery before
merge, in which case no comparator preparation evidence may cite it. A weakening after
evidence governed by this wrapper exists may not be applied retroactively.

## D167 — Reproduction operator documentation follows harness-clone custody, not direct-checkout mounting

2026-12-12. **Documentation/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry reconciles operator-facing reproduction
documentation with already implemented D161/D164 machinery; it is not numerical evidence and
does not alter any measured value.

Independent verification found that `docs/REPRODUCTION.md` still described the pre-D161
operator boundary: direct repository read-only mounts, linked-worktree common-git mounts, and
launcher clean-tree preflight refusal before image build. Those statements contradicted the
harness actually launched after D161/D164. The wrapper now clones exact `HEAD` into a private
harness, authenticates the audit helper as pinned blob bytes, executes it in isolated Python,
audits the fresh clone before build, builds only from that harness, mounts only that harness,
and launches the immutable image ID emitted by `docker build --iidfile`. Launcher-checkout
dirt is non-input rather than something inspected through executable Git status/diff filter
paths.

The reproduction documentation now states that boundary directly. It continues to document
the separate in-container closed-world check over the fresh audited harness and the immutable
`git archive HEAD` extraction used by both measurement drivers. This correction creates no new
end-to-end pass claim. It removes a governance mismatch that could have led an operator or
reviewer to audit the wrong custody boundary.

**Reverses if:** a later dated pre-measurement decision replaces the harness-clone boundary
with a stronger authenticated construction and updates the operator documentation in the same
change; or the owner/maintainer rejects this machinery before merge, in which case no
reproduction evidence may cite it. A weakening after evidence governed by this boundary exists
may not be applied retroactively.

## D166 — Comparator source-asset custody never inspects mutable executable Git filter paths

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs upstream comparator source-asset
custody and fetch preparation only; it is not numerical evidence and does not alter any
measured value.

The pre-D166 `_verify_source_asset()` path ran `git status` on an existing upstream clone
before exact pinned-tree byte validation. Even with ambient/global/system Git configuration
isolated, ordinary repository-local `.git/config` and `.git/info/attributes` can arm a
clean/smudge filter command. Because status content-converts same-size dirty tracked bytes,
that inspection executed unauthenticated mutable metadata before the failure that would later
refuse the dirty asset. `fetch_comparators.sh` compounded the same class by reusing ignored
existing clones and fetching/checking out inside them before validation. This was the same
execution class D161 removed from launcher checkouts, but it remained in comparator asset
custody.

Source-asset custody now performs no porcelain/status inspection at all. Revision resolution
and tree enumeration remain read-only exact-object plumbing, while every tracked regular-file
byte and mode is recomputed from the pinned commit tree and every extra execution-visible
payload is refused. Dirty or substituted bytes therefore fail closed through exact-object
comparison rather than invoking conversion machinery. A regression fixture arms a real local
filter, proves ordinary status executes it, then proves custody validation rejects the
substituted bytes without executing it. Fetch preparation now destroys and replaces ignored
upstream checkouts before any Git operation on them, so no stale mutable local metadata is
reused as an execution input. The Git subprocess environment reduction remains necessary for
ambient configuration but is not treated as authority over repository-local metadata.

This does not claim protection against post-validation same-user mutation, object-database
rewrites outside disabled replacement lookup, hostile Git/container/kernel binaries, host
compromise, or network supply-chain substitution beyond pinned object and checkpoint hashes.
It closes the demonstrated pre-authentication execution seam through ordinary mutable
repository metadata.

**Reverses if:** a later dated pre-measurement decision replaces the mutable-clone lifecycle
with a stronger authenticated archive/object extraction design whose preimage and path custody
are independently verified; or the owner/maintainer rejects this machinery before merge, in
which case no comparator preparation evidence may cite it. A weakening after evidence governed
by this custody path exists may not be applied retroactively.

## D142 — Shared-input identity and production chronology are machine-checkable admissibility requirements

2026-12-12. **Machinery defect correction under D135. No frozen pre-registration text,
measurement contract, result artifact, corpus input, pilot value, human label, comparator
outcome, licence representation, external hosted write, owner decision, or scientific outcome
is edited or created.** H1a remains `UNTESTED`, and the owner decision about independent-source
versus teacher-student substitution semantics remains unchanged and required.

Independent adversarial verification demonstrated two fail-closed custody defects in the D135
oracle. First, both roles could name the same shared input artifact while binding it to
different byte hashes, and a shared dependency could be omitted from `shared_input_artifact_ids`
while remaining in the dependency closure. Second, production could start before its frozen
inputs were sealed, or a label batch could be sealed before production ended. Those are
machine-checkable contradictions in declared custody evidence; admitting them under
`SEPARATION_POLICY_SATISFIED` overstated only policy conformance, never independence, but even
that limited conformance was false.

The correction requires the shared dependency closure disclosed in each role ledger to match
that role's frozen shared-input set exactly, requires the reference and candidate shared-input
artifact identity/hash maps to agree, reconciles same-named shared/external dependency artifact
hashes across roles, treats common or byte-identical frozen inputs as machine-detectable shared
inputs even if hostile evidence mislabels their producer role, and rejects the two impossible
production chronologies above. Positive
verdict role summaries now also hash-bind the role declaration, frozen-input manifest, and
production-run manifest objects they rely on; failure verdicts use explicit zero digests as
before. Regression fixtures in `tests/test_lsa_admissibility.py` cover exact cross-role shared
hash substitution, omitted shared-input disclosure, both chronology contradictions, and the
expanded positive hash binding. These are synthetic machinery corrections only. They do not
repair D038's terminal probe/judge lineage, prove source independence, compute agreement,
select an arm, alter measured or terminal artifacts, or create any scientific outcome.

**Reverses if:** the owner or maintainer rejects this defect correction before merge; a defect
in the shared-input reconciliation, chronology checks, or regression fixtures is demonstrated
and corrected under a new dated entry; or a future governed schema revision replaces this
custody evidence model. No reversal may retroactively convert `SEPARATION_POLICY_SATISFIED`
into independence proof, an H1a verdict, or arm selection.

## D145 — Production source artifacts cannot bypass the frozen-input boundary through ledger-only raw inputs

2026-12-12. **Machinery defect correction under D135. No frozen pre-registration text,
measurement contract, result artifact, corpus input, pilot value, human label, comparator
outcome, licence representation, external hosted write, owner decision, or scientific outcome
is edited or created.** H1a remains `UNTESTED`, and the owner decision about independent-source
versus teacher-student substitution semantics remains unchanged and required.

Independent adversarial verification of the D142 repair demonstrated a scoped-reconciliation
bypass: a schema-conformant ledger could connect an unfrozen `synthetic_frames` artifact to the
sealed rows through a `raw_input` edge while omitting that artifact from the frozen input
manifest and custody read set. Because the artifact could be labelled role-produced, neither
the shared/external frozen-input consistency rule nor the cross-role frozen-input
reconciliation ruled it out. Both roles could therefore declare the same artifact identifier
with different hashes, or byte-identical inputs under divergent identifiers, and still obtain
`SEPARATION_POLICY_SATISFIED`; even a one-role unfrozen raw input was admitted. That was false
policy conformance over machine-readable evidence, not merely the unavoidable residual that a
ledger cannot prove undeclared copying.

The correction defines every terminal-ancestry artifact with no declared parent as a
production source. Such a source must be present in the same role's frozen input manifest with
the same artifact identity and hash. Once inside the frozen manifest, D142's common-identity
and byte-identity reconciliation applies across roles, and the custody read-set rule covers its
hash. A ledger-only raw input can no longer bypass freezing by self-labelling as role-produced.
Regression fixtures cover a one-role unfrozen raw input and the cross-role ledger-only
same-identity/different-hash attack; contamination fixtures now declare their teacher or copied
source artifacts as frozen/custody-read inputs where necessary so the contamination tests
continue to isolate the lineage defect rather than the freeze omission. These are synthetic
machinery corrections only. They do not repair D038's terminal probe/judge lineage, prove
source independence, detect an input misrepresented as derived from a frozen parent, compute
agreement, select an arm, alter measured or terminal artifacts, or create any scientific
outcome.

**Reverses if:** the owner or maintainer rejects this defect correction before merge; a defect
in the production-source closure or its regression fixtures is demonstrated and corrected under
a new dated entry; or a future governed schema revision replaces this custody evidence model.
No reversal may retroactively convert `SEPARATION_POLICY_SATISFIED` into independence proof, an
H1a verdict, or arm selection.

## D149 — LSA verdicts bind free-form provenance identifiers by digest, never as prose

2026-12-12. **Synthetic evidence-custody machinery correction before any H1a measurement,
corpus access, human labeling, comparator inference, licence acceptance, endpoint spend or
owner decision.** No frozen pre-registration text, historical result, label row, scientific
outcome, tolerance or paper source is edited or created. This entry governs only the synthetic
admissibility evidence object boundary; it is not H1a evidence and does not select an arm.

Independent exact-head verification demonstrated that attacker-controlled free-form provenance
metadata was copied verbatim into a positive `PairwiseAdmissibilityVerdict`. Changing the
synthetic candidate `source_instance_id` to the exact prose `H1a holds` still produced exit
status zero and `SEPARATION_POLICY_SATISFIED`; the emitted machine-readable object literally
carried those H1a verdict words even though `proof_class` remained
`policy_conformance_not_independence` and `scientific_effect` remained `none`. The overclaim
scanner matched underscore-shaped machine tokens and missed case/whitespace/punctuation
variants. That contradicted the lane's positive-status boundary.

The correction removes raw free-form evidence identifiers from verdicts. The public object now
carries `policy_id_sha256` and per-role `source_instance_id_sha256`, each a digest of the
canonical JSON string identifier, while retaining the evidence-file hashes already present.
The input evidence schema still requires the original identifiers so lineage and collision
checks can compare exact declared identities inside the evidence bundle; they simply do not
become verdict prose. The anti-overclaim scanner additionally normalizes case, whitespace,
underscores and punctuation before matching forbidden verdict tokens, defense in depth rather
than the primary boundary. Regression fixtures cover the verifier's exact `H1a holds` byte
mutation, absence of raw fixture policy/source identifiers in positive verdicts, distinct
per-role identifier digests, and normalized punctuation/whitespace matching.

This does not claim to prove semantic independence or detect false-but-internally-consistent
provenance. Undeclared copying, paraphrase, memory, shared pretraining and correlated errors
remain outside the machine oracle, as already documented. Failure-review details may still
summarize machine-generated defect classes; any future verdict field that copies evidence
text must be digest-bound, suppressed, or governed by a dated pre-measurement correction before
use.

**Reverses if:** a later dated pre-measurement decision replaces this digest-only public
identity boundary with a stronger schema before any H1a measurement; or the owner/maintainer
rejects this synthetic machinery before merge, in which case it may not be cited as separation
evidence. No weakening may be applied after any H1a-relevant output exists.

## D151 — LSA failure-detail suppression uses the same normalized claim boundary as verdict scanning

2026-12-12. **Synthetic machinery/evidence-custody correction. No human labels, corpus access,
label production, H1a measurement, arm selection, scientific result or owner decision exists
or is created.** No historical result, frozen pre-registration text, comparator protocol,
tolerance or measured value is edited. This entry governs only the synthetic label-source
admissibility verdict boundary.

D149 added normalized overclaim scanning to the public verdict object, but failure-detail
suppression still matched the unnormalized uppercase reason text. A punctuation- or
whitespace-separated hostile string such as `H1a-holds` could therefore pass the suppression
stage and then be caught only by the final verdict validator as an internal assertion. That
shape did not emit a positive or laundering verdict, but it turned hostile evidence text into
a constructor crash instead of the intended typed fail-closed inadmissibility object.

The correction uses one normalization rule for both stages: non-alphanumeric characters fold
to underscores before the closed overclaim-token screen is applied. Failure details hitting
that screen, or the factory/worker identifier screen, are replaced by a fixed suppression
notice before they enter the verdict. A regression fixture requires the punctuation variant
not to reach the serialized verdict and requires the typed constructor to return rather than
raise. This is defense in depth for the D149 digest boundary; it is not proof of independence
and does not make policy conformance scientific evidence.

**Reverses if:** a later dated pre-outcome decision replaces the public failure-detail
boundary with a stronger structured/digest-only mechanism before any real label-source
admissibility use; or the owner/maintainer rejects this machinery before merge, in which case
no measurement may cite it. No weakening may apply retroactively after output governed by this
boundary exists.

## D162 — LSA failure details digest-bind artifact identifiers instead of matching hostile prose

2026-12-12. **Engineering/admissibility-custody correction before any corpus labels, human
labels, comparator measurement, corpus access, licence acceptance, endpoint spend or scientific
outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte,
paper source or owner decision is edited or created. This entry governs synthetic label-source
admissibility machinery only; it is not H1a evidence, does not select an arm and does not alter
the positive proof-class boundary.

D149/D151 correctly prevented attacker-controlled provenance strings and documented punctuation
or whitespace variants from laundering positive verdicts into science. Their failure-detail
boundary still relied on recognizing normalized overclaim token sequences inside free-form
artifact identifiers. That is the wrong enforcement shape: punctuation inserted inside one word,
such as an obfuscated hold or approval phrase, can evade any finite exact-token matcher while
the raw evidence-controlled identifier is interpolated into a serialized negative verdict. The
negative machine status remains typed and no positive laundering occurs, but hostile prose still
enters the public evidence object.

The correction removes that class structurally rather than expanding the blocklist. Dependency
failure reasons no longer interpolate raw artifact identifiers. They interpolate only the
canonical-JSON SHA-256 digest of the identifier for production-source, frozen-input, shared and
shared/external artifact identity failures. The digest preserves pairwise review usefulness
without giving evidence-controlled text a public prose channel. The normalized overclaim scanner
remains a fail-closed backstop across the complete verdict object, and `_safe_reason_details`
remains a second backstop for any future reason path. Regression coverage injects an identifier
with intra-token obfuscated overclaim prose, proves the raw spelling is absent from the complete
serialized verdict, requires the digest-bound detail, and requires final verdict validation to
pass as machinery. Existing ledger-only, shared-input and laundering fixtures are updated to the
same digest contract.

This does not make policy conformance independent evidence, does not weaken contamination,
chronology, shared-input, laundering or custody checks, and does not claim H1a. Hostile evidence
may still control whether a typed failure occurs; it may not control prose inside the failure.
Malicious implementation binaries or host compromise remain outside the boundary.

**Reverses if:** a later dated pre-measurement decision replaces digest binding with a stronger
structural encoding of failure identifiers; or the owner/maintainer rejects this machinery before
merge, in which case no LSA machinery evidence may cite it. Reintroducing raw free-form artifact
identifiers into public verdicts after evidence governed by this boundary exists may not be
applied retroactively.

## D163 — LSA failure-detail custody binds every evidence-controlled prose channel

2026-12-12. **Engineering/admissibility-custody correction before any corpus labels, human
labels, comparator measurement, corpus access, licence acceptance, endpoint spend or scientific
outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte,
paper source or owner decision is edited or created. This entry governs synthetic label-source
admissibility machinery only; it is not H1a evidence, does not select an arm and does not alter
the positive proof-class boundary.

D162 closed raw artifact identifiers in dependency failures, but completing the same custody
boundary requires treating every evidence-controlled spelling as hostile: unexpected object
member names, duplicate JSON member names, duplicate primary object identities, missing
evidence-path strings and evidence filenames can all carry prose even when the machine-readable
status remains a typed failure. Keeping any such channel and relying on a finite claim-word
scanner would recreate the D162 bypass family in a neighboring surface.

The correction therefore separates review labels from evidence-controlled bytes everywhere the
loader can emit a failure detail. Unexpected object members are reported by canonical-JSON
SHA-256 digest; duplicate JSON members by digest; duplicate primary object identities by digest;
missing evidence references by fixed role/slot labels rather than bundle-controlled path text;
and loaded evidence files carry fixed logical labels (`policy`, `sample_plan`,
`role:field`, `role:custody_attestations[index]`) for canonicalization and identifier-screen
failures rather than attacker-chosen filenames. Existing schema constants such as expected field
names and closed enum names remain plain text because they are protocol vocabulary, not evidence
input. The normalized overclaim scanner and `_safe_reason_details` remain fail-closed backstops,
but no longer carry the boundary alone. Regression coverage injects hostile spellings into each
of those surfaces and requires the raw spelling to be absent from the complete serialized verdict
while the typed failure and final verdict-object validation still pass.

This does not make policy conformance independent evidence, does not weaken contamination,
chronology, shared-input, laundering or custody checks, and does not claim H1a. Hostile evidence
may still control whether a typed failure occurs; it may not control prose inside the failure.
Malicious implementation binaries or host compromise remain outside the boundary.

**Reverses if:** a later dated pre-measurement decision replaces digest/fixed-slot binding with
a stronger structural encoding for every failure-detail identifier; or the owner/maintainer
rejects this machinery before merge, in which case no LSA machinery evidence may cite it.
Reintroducing raw evidence-controlled spellings into public verdicts after evidence governed by
this boundary exists may not be applied retroactively.

## D136 — Prefreeze synthetic lens-aware parametric ego-motion machinery for issue 38

2026-12-12. **Prefreeze machinery decision made before the issue-38 experiment artifact exists.** No frozen pre-registration text, rubric text, production speed rule, corpus artifact, historical measured value, licence posture, or exposure claim is edited or created. This is post hoc synthetic machinery evidence only; nothing registered is changed.

The experiment governed by `scripts/egomotion_parametric_contract.json` measures what a lens-aware parametric ego-motion model can and cannot remove under exact synthetic geometry. Its primary evidence layer is finite-motion analytic flow at the declared pipeline resolution. A small deterministic rendered-Farneback layer is estimator-interaction evidence only. The experiment is not corpus evidence, exposure evidence, NC-f, NC-dc, H1a, or the licensed Ego4D control; it does not retire A11 or A14; it does not validate a production replacement for `src/cyclegraph/signal/speed.py`; and it cannot recover absolute metric translation or scene depth from monocular flow.

The contract freezes the resolution, pair interval, camera scaling rule, scene families, motion cases, hand-motion cases, mask degradations, model variants, fitting controls, deterministic seeds, rounding rule, deletion expectations, row schema, and exact comparison mode before outcome rows exist. The candidate model family is a Kannala-Brandt rotational basis plus fixed-order planar translation coefficients. Pinhole, rotation-only, translation-only, fronto-parallel translation, unweighted, hand-inclusion, and invalid-pixel variants are deletions or negative controls. Oracle-depth cancellation is diagnostic only and is never deployable evidence.

The artifact is `results/egomotion_parametric.json`. It must carry `synthetic_machinery_evidence: true`, `corpus_evidence: false`, `exposure_evidence: false`, and `registered_claim_impact: "none"`; it must bind the contract hash; and it must report scalar baseline, candidate, irreducible depth-unaware, and oracle diagnostic residuals as separate quantities. Within the frozen depth-unaware parametric model class, translation parallax cannot be driven exactly to zero when depth varies, so reaching the computed depth-unaware floor is model-class machinery evidence rather than a universal impossibility proof or real-world validation. Aggregates are descriptive over the fixed synthetic design and carry no confidence intervals or population language.

Production integration, rubric change, corpus inference, external access, licence acceptance, paid compute, pretrained-model inference, or any scientific claim beyond the labelled synthetic machinery evidence is outside this decision. Existing artifacts are read-only inputs. The writer uses the repository's atomic artifact boundary and comparison mode refuses to overwrite the reference artifact.

**Reverses if:** a defect is found in this prefreeze design before outcome rows exist, in which case a new dated entry quotes and supersedes the defective design; or the owner/maintainer rejects the machinery before merge, in which case it is superseded without any scientific consequence. A change to grids, thresholds, seeds, schema, model ordering, or deletion expectations after outcome rows exist is post-outcome governance and may not be applied retroactively.

## D137 — Post-outcome issue-38 metric correction: exact rotation-depth cancellation is structural, not a tiny nonzero floor

2026-12-12. **Post-outcome machinery correction before the issue-38 artifact is committed or cited.** The first local regeneration of `results/egomotion_parametric.json` exposed a metric-semantic defect: on pure-rotation rows, floating-point evaluation of two independently constructed finite-motion fields left a tiny nonzero numerical residue in the field named `irreducible_depth_unaware_rms_px`, and ratios against that residue became enormous even though rotation is exactly depth-independent in the geometry. The defect is in the metric serialization semantics, not in the pre-registration, the frozen scene/motion grid, model ordering, thresholds, seeds, or any scientific outcome claim.

The correction is narrow and structural: when a row's translation vector is exactly zero, the depth-unaware irreducible translation-parallax residual is exactly zero by rotation-depth independence, not a small positive value to be inferred from floating-point subtraction noise. Ratio fields against that exact zero remain explicit absence (`null`), never infinity or a large finite number. No grid row, model variant, coefficient ordering, threshold, deletion expectation, fitting control, or rounding rule is changed. The prior local output is not committed evidence; the corrected artifact is regenerated wholesale through the governed writer, and this entry is the transparency record for the correction.

This correction does not alter the reading of any outcome. It does not make the synthetic experiment corpus evidence, exposure evidence, NC-f, NC-dc, H1a, the licensed Ego4D control, production validation, or evidence retiring A11/A14.

**Reverses if:** the rotation-depth independence premise or the finite-motion truth implementation is shown defective, in which case the affected exact-field rows are revisited under a new dated entry; or the owner/maintainer rejects this correction before merge, in which case the artifact may not be cited.

## D140 — Post-outcome issue-38 geometry and axis-semantics correction before independent re-verification

2026-12-12. **Post-outcome machinery correction before the issue-38 artifact is merged or cited.** Independent verification of the first committed branch state found two implementation defects, neither of which is repaired silently. First, sloped and piecewise plane construction solved `distance / (unit_ray · normal)` even though the finite-motion renderer interprets the stored `depth_m` field as z-depth; the exact plane z-depth requires the additional `unit_ray_z` factor. Second, the frozen labels `rot_yaw` and `rot_pitch` had their first two rotation-vector components transposed relative to the repository's established axis semantics: pitch is rotation about x, yaw about y, and roll about z. The committed artifact produced under those defects is branch-local review evidence only and is superseded wholesale, not edited in place as a historical record.

The correction is narrow. Plane construction now writes exact z-depth for the declared plane; the frozen yaw and pitch motion vectors now match their labels and the repository's existing synthetic-control semantics; vector/coefficient serialization uses the contract rounding rule rather than a separate hard-coded precision; the writer refuses to replace an existing artifact unless `--overwrite-reference` is explicitly supplied, while exact comparison regeneration remains the normal reproduction path. Focused regression tests now prove plane membership in camera coordinates, axis-label agreement against the pre-existing analytic flow implementation, strict contract rotation components, and refusal to overwrite an existing artifact silently.

No scene family, row grid, seed, model ordering, fitting control, deletion family, threshold, or scientific interpretation is changed. The corrected artifact remains exact synthetic machinery evidence only. It is not corpus evidence, exposure evidence, NC-f, NC-dc, H1a, the licensed Ego4D control, production validation, or evidence retiring A11/A14. The correction also does not establish heterogeneous-host or containerized machine-class reproduction.

**Reverses if:** the plane/z-depth geometry, Rodrigues-vector convention, or agreement with the pre-existing analytic control is shown defective, in which case the regenerated rows are revisited under a new dated entry; or the owner/maintainer rejects this correction before merge, in which case the artifact may not be cited.

## D144 — Post-outcome issue-38 exact-head verification repairs: portable artifact identity, combined yaw, piecewise plane orientation, pinhole yaw sign, and comparison overwrite custody

2026-12-12. **Post-outcome machinery correction before the issue-38 artifact is merged or cited.** Independent adversarial verification of exact head `7242cb71e66f004848505e8953347db3bb9395f9` demonstrated five merge-blocking machinery defects after D140. The artifact produced under those defects is branch-local review evidence only and is superseded wholesale through the governed writer, not edited in place as a historical record. No frozen pre-registration text, rubric text, production speed rule, corpus artifact, historical measured value, licence posture, comparator outcome, or exposure claim is edited or created.

The demonstrated defects and corrections are these. First, the artifact embedded the implementer lane's absolute contract path, so exact comparison depended on checkout location. The writer now serializes a stable repository-relative contract identity and refuses a governed contract path that resolves outside the checkout. Second, `comb_yaw_trans` still carried its nonzero rotation in the pitch/x slot. Its prior vector `[10.0, 0.0, 0.0]` in `scripts/egomotion_parametric_contract.json` is corrected to `[0.0, 10.0, 0.0]`, matching yaw about y under the repository's established `[pitch/x, yaw/y, roll/z]` semantics. Third, the prior `left_wall` normal `[1.0, 0.0, 0.2]` in the same contract gave no finite positive-depth intersection on any valid ray in its declared image region. The x component is corrected, giving normal `[-1.0, 0.0, 0.2]`; scene construction now fails loudly when any declared piecewise plane does not intersect every valid declared ray in front of the camera, rather than silently leaving a NaN hole or substituting fallback depth. Fourth, the pinhole deletion's yaw rotational basis had the wrong vertical-component sign for the row-vector camera-motion convention and is corrected as a model-basis repair, not a tolerance or solver adjustment. Fifth, comparison mode could replace a pre-existing non-reference output after a successful comparison. It now refuses any existing output before measurement unless `--overwrite-reference` is explicitly supplied, uses the repository's no-replace admission boundary for fresh writes so a check/write race cannot silently replace one, and leaves the separate reference-alias refusal unchanged.

No experiment row, seed, model ordering, fitting control, deletion family, threshold, rounding rule, or scientific interpretation is changed. The necessarily corrected frozen inputs are limited to the combined-motion axis placement and the physically impossible left-wall orientation; the other repairs are implementation or custody repairs. The regenerated artifact remains exact synthetic machinery evidence only. It is not corpus evidence, exposure evidence, NC-f, NC-dc, H1a, the licensed Ego4D control, production validation, or evidence retiring A11/A14, and it establishes no heterogeneous-host or containerized machine-class reproduction claim.

**Reverses if:** the portable-identity boundary, yaw/pitch axis semantics, piecewise-plane orientation or positive-depth invariant, pinhole row-vector rotational basis, or overwrite-custody rule is shown defective, in which case the regenerated rows are revisited under a new dated entry; or the owner/maintainer rejects this correction before merge, in which case the artifact may not be cited.

## D168 — Exact audit bootstrap disables Python site processing as well as isolated path mode

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, historical result, tolerance, seed, artifact byte, paper source or
owner decision is edited or created. This entry governs reproduction, semantic-replication,
and comparator launch machinery only; it is not numerical evidence and does not alter any
measured value.

Independent verification demonstrated that `python3 -I` is not a complete audit-bootstrap
boundary when `python3` is an ordinary virtualenv interpreter. Isolated mode ignores ambient
`PYTHONPATH` and user-site inputs, but Python still runs site initialization. A conventional
ignored in-checkout `.venv` can therefore execute mutable `sitecustomize.py` or `.pth` payload
bytes before the first line of the pinned audit helper, even though the interpreter binary is
unmodified. This is inside the mutable-checkout-payload class D159/D160 intended to exclude.
D159 also described the helper's script directory imprecisely: under isolated script execution
the script directory is absent from `sys.path`, not merely replaced by the private harness
parent.

The correction executes the pinned audit helper through a reduced environment as
`python3 -I -S`, combining isolated mode with disabled site initialization and excluding
ambient Python/loader execution variables from that bootstrap process. Regression fixtures
create a venv-shaped ignored `.venv` in
the mutable launcher checkout, prove `sitecustomize.py` executes under `python3 -I` and does
not execute under `python3 -I -S`, then run each container wrapper with that venv first on
`PATH`; the payload must not execute, while the exact harness audit and fake-Docker custody
assertions still pass. This does not make a malicious Python/Git binary, dirty launcher shell
text, direct object-database mutation, hostile Docker daemon, post-check mutation or host
compromise part of the claimed boundary. It closes the demonstrated ordinary-interpreter site
initialization channel before audit.

**Reverses if:** a later dated pre-measurement decision replaces this bootstrap with a stronger
authenticated interpreter or non-Python audit mechanism; or the owner/maintainer rejects this
machinery before merge, in which case no reproduction evidence may cite it. A weakening after
evidence governed by these wrappers exists may not be applied retroactively.

## D169 — Comparator measurement containers run without network capability

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, registration, schema, seed, threshold, model semantics, historical
result, artifact byte, paper source or owner decision is edited or created. This entry governs
the canonical comparator launch wrapper only; it is not numerical evidence and does not permit
a comparator outcome row.

Comparator asset acquisition is a preflight act with pinned source commits, licence evidence
and checkpoint hashes. Once the audited measurement container starts, network access is an
uncontrolled input channel rather than a requirement: upstream code, package machinery or a
missing cache entry must not be able to substitute bytes, mutate custody state, or conceal an
external dependency after the freeze/asset gates. The comparator harness already verifies the
RAFT checkpoint before model construction precisely because torchvision's implicit download
path is not measurement custody.

The wrapper now launches the comparator container with Docker `--network none`. The image
build and explicit preflight asset-fetch stages remain outside the measurement container;
they are the only network-capable acquisition stages. Regression assertions require the
network-disable arguments in the recorded launch argv. This does not claim protection against
a hostile Docker daemon, host compromise, post-check mutation, direct object-database mutation,
or network supply-chain substitution during the separately governed build/fetch stages. It
closes network access during measurement execution itself. No comparator inference is
authorized or created by this repair.

**Reverses if:** a later dated pre-measurement decision implements a stronger network
namespace or explicit proxy boundary; or the owner/maintainer rejects this machinery before
merge, in which case no comparator preparation evidence may cite it. A weakening after
evidence governed by this wrapper exists may not be applied retroactively.

## D170 — Comparator reference inputs and outcome admission use separate mounts

2026-12-12. **Engineering/evidence-custody correction before any comparator measurement,
corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen
pre-registration text, registration, schema, seed, threshold, model semantics, historical
result, artifact byte, paper source or owner decision is edited or created. This entry governs
the canonical comparator launch wrapper only; it is not numerical evidence and does not permit
a comparator outcome row.

D165 correctly refused symbolic host `results/` overlays, but the remaining design still
mounted the mutable launcher checkout's `results/` directory over `/work/results`. That made
the mutable directory both the supposed source of protected reference bytes and the outcome
destination. Hash pinning reduced accidental substitution but did not make the overlay exact
harness input, and it left a time-of-check/time-of-use mutation seam that the exact-clone
boundary otherwise excludes.

The wrapper now leaves the audited harness's own committed `results/` bytes untouched at
`/work/results` and mounts the launcher checkout's `results/` directory only at the distinct
`/comparator-outcome` destination. The measurement writes `/comparator-outcome/
flow_gain_prior_methods.json`, which lands at the stable host outcome path without making
mutable host result bytes readable as measurement reference input. Regression assertions
require the separate output mount, forbid the old `/work/results` overlay, and require the
explicit output argument in recorded launch argv. This does not claim protection against a
post-check same-user race, hostile Docker daemon, host compromise, direct mount-namespace
manipulation, or malicious harness code; it closes the ordinary mutable-results input overlay.
No comparator inference is authorized or created by this repair.

**Reverses if:** a later dated pre-measurement decision implements a stronger write-once
output-capability or copyback boundary; or the owner/maintainer rejects this machinery before
merge, in which case no comparator preparation evidence may cite it. A weakening after
evidence governed by this wrapper exists may not be applied retroactively.

## D171 — LSA numeric-overflow and missing-reference failures remain typed evidence failures

2026-12-12. **Engineering/evidence-custody correction to synthetic label-source
admissibility machinery only.** No H1a measurement, corpus labels, scientific ruling,
comparator row, frozen pre-registration text, historical result, artifact byte, owner
decision or exposure claim is created or edited.

Independent exact-head verification demonstrated that Python's JSON parser converts finite
tokens such as `1e999` to non-finite floating-point `inf`. A hostile row could therefore pass
parsing, then make canonical serialization raise before the evaluator returned its typed
schema failure. That violated the documented profile that hostile input exceeding strict
parser or serializer limits is a schema failure, never an evaluator crash.

The strict parser now rejects overflowed floating-point literals at parse time rather than
admitting non-finite values. Regression fixtures cover an overflowing extra row member and an
overflowing `row_index`; both must produce a valid typed `INADMISSIBLE_SCHEMA` verdict rather
than an exception or missing verdict. Missing top-level policy/sample-plan references are
also reported through their fixed logical evidence slots instead of only an exception-class
label. This is failure-shape custody repair, not a relaxation: finite wrong-type values,
unknown fields, ordering defects, noncanonical bytes, duplicate members and schema violations
remain fail-closed.

**Reverses if:** a future dated pre-measurement decision replaces the parser with a stricter
exact-decimal or schema-complete numeric profile; or the owner/maintainer rejects this
machinery before merge, in which case no evidence may cite it. A weakening after verdicts
governed by this machinery exist may not be applied retroactively.

## D172 — LSA closed-enum validation is type-safe before set membership

2026-12-12. **Engineering/evidence-custody correction to synthetic label-source
admissibility machinery only.** No H1a measurement, corpus labels, scientific ruling,
comparator row, frozen pre-registration text, historical result, artifact byte, owner
decision or exposure claim is created or edited.

Independent exact-head reverification demonstrated that hostile unhashable wrong types such
as `[]` or `{}` in closed-enum evidence fields could raise `TypeError` during Python set
membership validation. A malformed dependency artifact, frozen-input artifact, dependency
edge or custody attestation could therefore deny the typed failure object, contrary to the
canonical profile's requirement that wrong types are schema failures rather than evaluator
crashes.

Closed-enum admission now requires an exact string before set membership. The same type-safe
rule applies to verdict-object validation for status, reason codes and attestation classes.
Regression fixtures cover unhashable wrong types in frozen-input kind, dependency producer
role, dependency artifact kind, dependency edge type and custody attestation class through
the evaluator, plus malformed verdict enum fields through the public verdict validator. This
does not relax any schema boundary: those inputs remain `INADMISSIBLE_SCHEMA` or verdict
validation defects; valid string enum membership is unchanged.

**Reverses if:** a future dated pre-measurement decision replaces the schema layer with a
complete generated validator having equal or stronger typed-failure guarantees; or the
owner/maintainer rejects this machinery before merge, in which case no evidence may cite it.
A weakening after verdicts governed by this machinery exist may not be applied retroactively.

## D173 — LSA failure-detail ordering is deterministic across processes

2026-12-12. **Engineering/evidence-custody correction to synthetic label-source
admissibility machinery only.** No H1a measurement, corpus labels, scientific ruling,
comparator row, frozen pre-registration text, historical result, artifact byte, owner
decision or exposure claim is created or edited.

Independent exact-head reverification demonstrated that the evaluator's fixed-input
determinism guarantee was false for multi-defect dependency failures. Ancestor closure and
shared/external identifier intersections were iterated as hash-randomized Python sets. The
typed status remained correct, but ordered failure details—and therefore canonical verdict
bytes and digest-derived verdict identifiers—could differ across otherwise identical CLI
processes. Negative verdicts are evidence objects, so that process-dependent byte identity is
a custody defect even when no scientific claim exists.

Dependency failure detail emission now sorts closure members before appending digest-bound
details, and shared/external cross-role artifact mismatches are emitted in sorted identifier
order. Multi-token overclaim scanner diagnostics also use sorted token order. Regression
coverage mutates fixed synthetic bundles and compares complete CLI verdict bytes across
multiple explicit `PYTHONHASHSEED` values for both ledger-only multi-source failures and
shared-hash mismatch failures; the orchestrator's independent reproduction of the verifier's
five-seed ledger-only probe now yields one verdict byte hash and one verdict identifier. This
does not canonicalize or accept malformed evidence, does not suppress any defect, and does
not change valid positive evidence semantics; it only fixes deterministic emission order for
details already produced.

**Reverses if:** a future dated pre-measurement decision replaces the failure schema with a
canonical multiset/digest representation having equal or stronger deterministic custody; or
the owner/maintainer rejects this machinery before merge, in which case no evidence may cite
it. Any weakening after verdicts governed by this machinery exist may not be applied
retroactively.

## D174 — Coverage claim-status rendering is generated from the measurement card

2026-12-13. **Post-hoc documentation traceability correction only.** No registered hypothesis
changes status, no result artifact or scientific outcome is created, and no protocol, estimand,
evidence byte, comparator, custody, label-source or external hosted surface is changed.

The measured-coverage section previously presented several registered hypotheses as tested
when the machine-readable measurement card recorded them as untested. The section's registered
claim-status table is now regenerated from the same card already used for the README surface,
and its check is byte-exact. Adjacent coverage limits remain manually maintained because they
are not registered claim-status rows.

The blocked-work discussion no longer calls the existing judge/probe pair independent. It now
matches the label-source admissibility record: training on stored judge responses terminally
contaminates independent-source reading, while the future cleanly-separated-pair versus
substitution-semantics question remains open and undecided. This wording correction neither
repairs contamination nor selects an arm, and neither asserts nor removes any scientific
verdict.

**Reverses if:** a maintainer rejects this presentation-only correction before merge, or a
later dated decision replaces the single-card rendering boundary with a stronger traceability
mechanism. Reversal must restore truthful wording or the stronger mechanism; it may not
reintroduce status text that contradicts the measurement card.

## D175 — Canonical measurement environments are closed-world, with secret-free admission evidence

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte, paper source or owner decision is edited or created. This entry governs reproduction and replication evidence machinery only; it is not numerical evidence and does not permit a comparator outcome row.

The prior canonical child environment copied every ambient parent variable and then overwrote a small control set. That made unrecorded loader, Python, compiler, credential-bearing and dependency-selection variables potential numerical inputs even when their values were never printed in evidence. The canonical subprocess environment is now closed-world: only explicitly allowlisted operational variables pass through, canonical numerical controls dominate collisions, and driver-controlled exceptions such as the isolated protected-output capability and exact immutable-tree `PYTHONPATH` are added deliberately after construction. Comparator release identity variables are explicit allowlisted inputs because the frozen comparator harness already requires them.

Environment admission evidence is secret-free: admitted variable values are represented by digest and length, non-admitted parent variable names by digest/count, and no ambient environment copy is emitted. Runtime evidence also records measured Python/glibc/system/machine corroboration of the canonical container contract, explicitly separating corroborated fields from the residual self-attested base-image/platform fields that cannot be proven from inside the container.

**Reverses if:** a later dated pre-measurement decision replaces this boundary with a stronger authenticated runtime or admits another variable class; or the owner/maintainer rejects this machinery before merge, in which case no reproduction evidence may cite it. A weakening after evidence governed by this boundary exists may not be applied retroactively.

## D176 — RAFT checkpoint bytes are admitted before model construction and reproduction measurement has no network capability

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte, paper source or owner decision is edited or created. This entry governs synthetic RAFT reproduction machinery only; it is not numerical evidence and does not permit a comparator outcome row.

Torchvision's `weights=` constructor path can acquire or substitute checkpoint bytes during model construction. That is an acquisition channel, not measurement custody. The pinned RAFT checkpoint now has one central name/length/sha256 definition. A committed preflight helper acquires absent bytes outside the measurement container, refuses to overwrite mismatched existing cache bytes, and admits only the exact registered length/hash. On the canonical Linux boundary the cache root, `hub`, `checkpoints` and final checkpoint path are opened as a descriptor-pinned non-symlink chain with `O_NOFOLLOW`/`dir_fd`; symlinked or non-directory cache components refuse admission, and preflight temporary-file/hard-link writes are descriptor-relative rather than path-resolution writes through a mutable symlink. The measurement loader reads those local bytes, verifies them before model construction, constructs RAFT with `weights=None`, and loads the verified state dictionary explicitly. Reproduction preflight now treats absent or wrong bytes as a refusal rather than a reason to download during measurement.

Both byte-reproduction and semantic-replication containers now run with `--network none`, and the verified checkpoint cache mounts read-only. Acquisition remains possible only in the explicit preflight stage outside the measurement container. This does not claim protection against a hostile Docker daemon, host compromise, malicious Python/Git binary, supply-chain substitution during preflight, or mutation of the host cache after inspection beyond the read-only mount boundary.

**Reverses if:** a later dated pre-measurement decision replaces checkpoint custody with a stronger signed-content or hermetic-object-store boundary; or the owner/maintainer rejects this machinery before merge, in which case no reproduction evidence may cite it. A weakening after evidence governed by this boundary exists may not be applied retroactively.

## D177 — Machine-class evidence schema v2 records image, package, host and stability identity

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte, paper source or owner decision is edited or created. This entry governs machine-class reproduction evidence only; it is not numerical evidence and not arbitrary-host byte-equality evidence.

Machine-class evidence objects now carry schema version 2. In addition to the existing exact source commit/tree/blob identity (including the Dockerfile, `.dockerignore`, packaging metadata and constraint inputs that shape the build context), declared image boundary, immutable local image ID and canonical numerical contract, the wrappers pass Docker-inspected image config, rootfs diff IDs, metadata and Docker engine version for the exact image object launched; emitted config evidence represents environment/label values by digest and length rather than publishing them. Wrapper image tags are unique to commit and invocation because overwriting one shared mutable tag can make even an immutable build digest unavailable in the local image store before launch; Docker engine identity is recorded as builder-environment provenance rather than assumed stable across installations. Environment evidence records pinned package/wheel metadata digests where available. Because upstream wheel bytes remain unhash-locked in `constraints.txt`, that evidence is explicitly labelled local-image provenance rather than independent supply-chain proof. Host fingerprints now include homogeneous/heterogeneous CPU identity, cache topology, affinity, cgroup membership digests and NUMA topology digests where visible, while continuing to exclude hostnames, accounts, network identity, cloud instance identity and raw cgroup paths. Byte and semantic lanes compare start/end host fingerprints; a pass while the measured machine class changes is converted to a typed failure rather than silent evidence.

These additions are machine-class custody evidence. They do not independently prove image construction from the declared base, fixed physical hardware, hypervisor honesty, kernel behavior, or heterogeneous-host numerical portability; those residuals remain explicit.

**Reverses if:** a later dated pre-measurement decision supersedes this schema with a stronger signed evidence object; or the owner/maintainer rejects this machinery before merge, in which case no reproduction evidence may cite schema v2. A weakening after evidence governed by schema v2 exists may not be applied retroactively.

## D178 — Strict custody JSON and retraction/pilot gates fail closed on uninspectable input

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical result, tolerance, seed, artifact byte, paper source, retraction or owner decision is edited or created. This entry governs validation and evidence parsing only; it is not numerical evidence and does not alter any measured value.

Strict custody JSON already rejected duplicate object keys recursively and non-UTF8 input. It now also rejects nonstandard `NaN`/`Infinity` constants, numeric literals that overflow the finite float range, and integer literals beyond the canonical parser's fixed 4300-digit representability boundary, and inputs that exceed Python's parser nesting-depth boundary with a typed failure, so parser-specific non-finite, size-dependent or recursion-dependent values cannot enter custody comparison as either silent data or an untyped crash. The semantic reproduction contract remains hash-pinned and rejects duplicate, overlapping or shadowing rule patterns. Its governed schema is closed to unknown top-level, artifact, default-rule and rule keys so ignored extra fields cannot become shadow evidence; hostile wrong-typed rule kinds fail as typed schema errors rather than parser crashes; no contract byte or tolerance is changed. The canonical numerical probe contract, canonical container marker and torch preflight records use the same strict boundary where they are measurement-admission evidence, and the marker must carry exactly its four declared keys. The comparator outcome schema checker now refuses a well-formed non-object JSON payload as a typed schema failure before key-set or attribute access, so strict parsing cannot turn a hostile valid JSON scalar, array or null into an untyped checker crash.

The tracked-tree pilot-value gate now fails closed for non-UTF8 input in files it otherwise scans, while known binary artifacts remain outside its text/data domain. The retracted-claims gate now treats a non-UTF8 tracked text-scan input as a failure rather than a clear file, requires `pdftotext` to be present, to exit zero and to produce a non-empty PDF text layer, and excuses a retracted wording only when withdrawal language and that wording's exact numbered retraction label appear in the withdrawal window. A generic correction, a bare label, the wrong label or nearby prose about an unnumbered negative wording no longer excuses a hit. As-published files must name the exact label with withdrawal language in their opening correction.

**Reverses if:** a later dated pre-measurement decision replaces these gates with a stronger complete parser or scanner; or the owner/maintainer rejects this machinery before merge, in which case validation evidence may not cite it. A weakening after evidence governed by these gates exists may not be applied retroactively.

## D179 — Exact-head verification repairs close pass-admission, probe-shape and scanner residual gaps

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

Independent exact-head verification of the first issue-40 implementation showed four remaining failure families. First, schema-v2 machine-class evidence was emitted but a byte or semantic pass was not required to carry a complete, correctly lane-labelled shared evidence object; malformed non-list image `Env` or non-object `Labels` metadata could also be represented in a type-confused way. Pass verdict construction now validates the common schema-v2 object before success and converts missing or malformed evidence into `fail-machine-class-evidence-incomplete`; neither lane prints a success line before that admission has passed, and malformed image metadata shapes are redacted rather than emitted. This strengthens admission only and does not make local image evidence independent supply-chain or physical-machine proof.

Second, canonical probe manifests were compared without fully validating entry shape. Probe entries now require exactly their declared input/output hash, byte-count, schema and descriptor keys, exact digest syntax, nonnegative counts, object schemas, nonempty descriptor strings and nonnegative integer shape dimensions in both reference and actual readbacks. A malformed actual or reference entry is a typed probe-contract failure rather than an ignored shadow field or parser crash; no probe bytes, tolerances or numerical expectations changed.

Third, comparator artifact finiteness checking recursively descended untrusted object depth and could turn schema validation into a recursion failure. The checker is iterative and identity-memoized, and wrong-top-level/deep hostile payloads remain typed schema failures. Because comparator artifacts are parsed JSON, cyclic host objects are a defensive regression case, not an admitted serialization format.

Fourth, validation enumeration and scanner edges were under-specified. The retraction and pilot gates now use NUL-delimited tracked-path enumeration and fail closed on enumeration failure or undecodable tracked paths. Missing, dangling, symlinked or otherwise nonregular tracked inputs are typed failures rather than silently clear files or mutable-target dependencies. UTF-8 text is scanned even when it carries a suffix normally associated with binary formats; non-UTF8 bytes in unknown scan inputs fail closed. Opaque non-UTF8 image/model/archive bytes remain outside the lexical scanner's domain rather than being decoded as evidence; that is a precise residual limitation, not clearance of any UTF-8 text merely because of its suffix. Every tracked PDF suffix is scanned, not only the deposited paper, and PDF text is checked both raw and in a dehyphenated variant that joins line/page/indentation splits. The pilot-value reader also catches semantically exact keys hidden by JSON Unicode escapes, YAML Unicode escape spellings, unspaced JSON-style YAML flow mappings, and UTF-8 BOM-prefixed YAML/CSV/TSV keys. Semantically valid JSON that exceeds the scanner's parser size/depth boundary is an uninspectable-input failure rather than a validation crash. Retraction withdrawals require exact withdrawal language coupled to the exact numbered label within one sentence span, and a withdrawal already coupled only to a different numbered label in that clause does not excuse the target; coordinated or plural parenthesized label lists count only when the withdrawal grammar couples the whole list, not when prose merely mentions another label. To make the existing legitimate corrections satisfy that stronger rule without changing their substance, the correction notices in `writing/flow-is-not-hand-speed.md` and `docs/COVERAGE.md` now name the already-withdrawn R1/R2/R3/R4/R5 labels explicitly; no withdrawal scope, measured value or retraction-entry substance changed. These scanners remain lexical tripwires, not natural-language proof or proof of absence.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser or scanner; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D180 — Schema admission and validation gates require exact machine evidence, typed numeric rejection and scoped pilot allowances

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

Fresh adversarial schema probes after D179 showed that the first common machine-class validator still accepted some incomplete evidence shapes: a missing custody-input key, missing source-resolution key, missing declared image/environment members, numeric `2.0` in place of integer schema version `2`, malformed repository-digest strings, and the sentinel strings `absent` or `unparseable` in place of Docker engine identity. A non-object wrapper-supplied image config could also be emitted raw before the pass validator rejected it, which was safe for the pass verdict but not safe evidence construction for arbitrary operator-controlled values.

Schema-v2 admission is now closed rather than example-based. `source_identity`, `image_identity`, `environment_identity`, canonical-environment admission, runtime corroboration, package identity, and custody-input blob membership require their exact declared key sets. Source object IDs are checked against the declared Git object format length, schema versions must be integer `2`, nonempty repository digests must carry a sha256 digest shape, sentinel engine strings are not versions, image config and rootfs digests must be present, malformed config shapes are invalid evidence, and redacted `Env`/`Labels` entries must retain only digest/length metadata, including environment and label keys. Arbitrary image-config keys are no longer copied; the whole unsanitized config remains represented only by its digest, while a non-object config is emitted as a redacted malformed-type marker and rejected for pass admission. Package entries may record `absent` transparently, but a package recorded as present must carry version, metadata/record digests and file count. Wrapper-supplied machine-evidence JSON now crosses the same strict custody parser as other custody artifacts: duplicate keys, nonstandard constants, finite-float-overflowing literals, excessive integer/nesting boundaries and non-UTF8 input are malformed evidence rather than silent parser shadowing, and evidence emission refuses non-finite in-memory numbers rather than writing `Infinity`/`NaN` spellings that strict custody JSON rejects. The same probe wave showed that parser-representable oversized JSON integers were finite in the mathematical JSON sense but not safely representable in the comparator's float64 scoring boundary: NumPy finiteness checking could raise an untyped `TypeError` during artifact admission. Integer leaves are now admitted only when the scoring boundary can evaluate them as finite without type/overflow failure; oversized hostile integers remain typed schema/nonfinite failures rather than validation crashes. No valid finite integer inside the scoring boundary is rejected by this correction.

The same independent probe wave showed validation-gate defects outside the comparator schema. Explicitly negated text such as `R5 is not withdrawn` and selective plural parenthetical lists could be misread as withdrawal of R5; invisible Unicode format characters could split a published withdrawn wording; standard YAML explicit-key and anchored-key spellings could hide exact pilot keys; malformed or oversized CSV input could terminate the scanner with an untyped parser exception; and a path in `PILOT-VALUE-ALLOWLIST.txt` was a path-wide exception under which a new known-shape pilot field could be added silently. Withdrawal coupling now rejects direct negation, parenthesized coordination lists are admitted only through plural grammar that has no selective or negating qualifiers, format characters are removed before retraction matching, explicit/anchored YAML key spellings are included in the conservative scan, CSV/TSV parser-boundary exceptions become typed fail-closed hits, and every allowlisted pilot path is bound to the sha256 of the exact bytes already accounted for. Changing an allowlisted file now requires a deliberate reviewed digest update in the allowlist rather than passing under a path-wide exception.

These corrections remain lexical and operational. The retraction scanner is not natural-language proof: paraphrases, homoglyphs and false affirmative withdrawal prose remain outside what syntax can adjudicate. The YAML reader remains a conservative key-spelling scan rather than a complete YAML parser. A sha256-pinned allowance does not unpublish bytes already public and does not prove the digest update itself was scientifically justified; it makes the accretion visible and reviewable rather than silent.

These controls do not make local image metadata independent supply-chain proof and do not alter numerical inputs, measurements, tolerances or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces schema v2 with a formally stronger machine-class evidence schema; or the owner/maintainer rejects this machinery before merge, in which case reproduction evidence may not cite it. A weakening after evidence governed by this schema exists may not be applied retroactively.

## D181 — Post-verification machine evidence emission, withdrawal negation and comparator recomputation close their residual typed-failure gaps

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

Independent exact-head verification of commit `e06406287b52436e86fe0aa02d179a7b82419a8c` found that D180 was still incomplete in six concrete ways. First, the strict write helper refused non-finite numbers, but both lane drivers serialized evidence directly without `allow_nan=False`, pass admission did not itself reject non-finite, cyclic, non-JSON or oversized-integer in-memory evidence values, and the host fingerprint read the canonical container marker with permissive JSON parsing. The marker now crosses strict custody JSON, byte and semantic evidence emission use non-finite-refusing serialization, machine-class pass admission rejects values that cannot serialize as strict custody JSON before a pass verdict, and a serialization refusal is a write failure rather than a custody artifact containing `NaN` or `Infinity`. Second, image `Env` strings without `=`, empty environment keys, empty label keys and non-string/null label values were normalized into apparently valid digest rows. Those shapes are now redacted malformed evidence and are invalid for pass admission; valid nonempty environment/label metadata remains admissible. Third, unexpected rootfs and image-metadata members supplied by a wrapper were copied verbatim and could carry operator or secret text into otherwise passing evidence. Rootfs and metadata are now projected to their required identity keys; unexpected member names are represented only by count/digest as failure evidence and make admission fail rather than being copied.

Fourth, byte evidence validation canonicalized a quoted tilde path while creation and writing used the unexpanded original, so validation and the real write target could diverge. Byte evidence and semantic report paths are now expanded/resolved once and the same canonical path is used for admission checks and writes; canonicalization failures such as symlink loops are typed refusals rather than tracebacks. Fifth, withdrawal coupling inspected negation only between a label and a withdrawal verb, so explicit prose such as `This correction does not withdraw R5`, `Not withdrawn: R5` or `We never retract R5` could be misread as a withdrawal. Same-sentence negation before the withdrawal verb now refuses the excuse as well, without a short prefix-length hole. This remains conservative lexical coupling rather than natural-language proof. Sixth, standard YAML explicit keys written with the key on the following line or with a trailing comment still escaped the pilot-key scan. Those spellings, including flow-mapping explicit keys, are now included in the conservative YAML scan; the scanner remains a tripwire, not a complete YAML parser.

The same verification wave found two comparator artifact admission crashes. A mixed-type `malformed_json` list was sorted before its element types were established, producing an uncaught `TypeError`; entries are now type-checked before ordering. Finite but extremely large row values could overflow validator recomputation in `statistics.fmean`, producing an uncaught `OverflowError`; row-summary recomputation and downstream comparison audit errors now convert arithmetic overflow into typed schema/audit failure evidence rather than a traceback. Boolean count-valued schema fields also relied on Python's `bool`/`int` equality or subclassing in several places; exact integer types are now required. No numerical tolerance, comparator measurement, valid finite row semantics, or outcome artifact is created or changed by these corrections.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger machine-evidence schema, parser or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D182 — Post-verification exact-label coupling, closed machine identity and exact numeric schema types close second-round admission residues

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

Independent exact-head verification of commit `17662ed3b68b84106a5328c6c8b856f2adf85ae6` found that D181 was still incomplete. First, standard YAML double-quoted `\xNN` escapes could spell a semantically exact pilot key without tripping the conservative scan; `\xNN` is now expanded beside `\u` and `\U` spellings. Unicode format characters are stripped conservatively for pilot scanning, whitespace is unified for exact pilot-figure variants, HTML numeric/named character references are decoded conservatively, UTF-8 structured data keys under opaque image/media suffixes are scanned rather than cleared by suffix alone, malformed JSON keys written with `\uXXXX` escapes are scanned lexically, and additional visually hyphen-like line-break characters are joined in the PDF variant. Second, withdrawal coupling still accepted two local-syntax mismatches: a target label pre-seeded earlier in the sentence while the finite withdrawal verb applied to another label and the target was only followed by a separate predicate, and ambiguous/selective subject coordination such as `R4 or R5 is withdrawn` or `R4 rather than R5 is withdrawn`. Verb-first coupling now rejects post-target predicate/clause text outside a rigid conjunction list, and same-sentence selective or disjunctive markers before the withdrawal language reject the excuse. Coordinated simple forms remain admitted; complex prose may be conservatively rejected because this remains a lexical tripwire, not natural-language proof. Third, `RETRACTED-PHRASES.txt` itself was read through symlinked or otherwise mutable input before its type was validated. The control file is now admitted through the same tracked-regular-file boundary as other validation inputs, must be tracked, and missing/nonregular/non-UTF8/unparseable input is typed failure evidence, and PDF text extraction is bounded rather than potentially unbounded.

Fourth, redacted image-config evidence was shape-checked only at the digest fields actually read, so extra raw members could pass inside digest objects, rows, the labels object or the config object, negative byte counts were accepted, and omitted `Env`/`Labels` representations could be confused with legitimate absence. Redacted digests, rows and wrapper objects now require exact closed key sets and nonnegative exact integer byte counts, lane evidence top-level schemas are closed to either the shared evidence base or the exact lane record shape, and absent image `Env`/`Labels` inputs carry explicit absence sentinels; because the pinned image itself declares `ENV` entries, absent or empty image `Env` evidence is not pass-admissible. Fifth, host-fingerprint admission checked only its schema version, and closed-world environment admission did not require key/list consistency or restrict admitted passthrough keys to the explicit allowlist. Passing evidence now requires the complete sanitized CPU/cache/affinity/cgroup/NUMA/kernel fingerprint shape, rejects reduced fingerprints and unexpected or internally inconsistent CPU/container-marker fields, records platform-unavailable probes such as absent affinity support explicitly rather than failing validation-host typechecking, rejects non-allowlisted passthrough claims, requires admitted key lists to correspond exactly to their digest rows, requires dropped-key counts to match their digest inventory, closes package wheel identity rows and refuses absent numerical package rows in passing evidence, rejects duplicate repository digest rows, requires an empty canonical-runtime mismatch list rather than merely a list-shaped field, requires rootfs diff IDs and their digest to recompute consistently from the launched-layer object without recursion escape, Complete lane records also require the exact passing verdict, empty failure list, stable complete start/end host fingerprints whose bytes recompute as consistent rather than merely carrying a claimed-stable object, and machine-class/nonclaim boundary booleans rather than merely carrying the right key names. Comparator row admission additionally rejects negative vector-norm recoveries, exact-type-mismatched visibility or accuracy fractions, and a row-level CoTracker endpoint median that is negative or inconsistent with its nested measured median; canonical probe contracts require the exact governed contract-name, bit-rule and limit values rather than merely the presence of those keys. Withdrawal coupling is positive grammatical coupling rather than mere proximity: label-first forms require the target label in a rigid subject/coordination span, verb-first forms require a direct object/parenthetical or rigid list, plural parenthetical lists must have a consistent explicit distinct-label count, and any further exact-label reference or explicit continued-validity/contrastive clause after that list rejects the excuse. HTML character references are decoded for retraction scanning as they already were for pilot scanning, with Unicode mark/control-use characters stripped for exact visible-text matching. PDF dehyphenation covers Unicode dash punctuation rather than a fixed partial list. The pilot allowlist control file itself is admitted as tracked, regular UTF-8 input and duplicate paths are malformed control input. Validation Git enumeration uses the same ambient-`GIT_*`/config/replace-object/fsmonitor isolation boundary as reproduction custody. Unhashable hostile JSON values in censoring fields are typed schema failures rather than validator crashes. Sixth, non-JSON in-memory evidence such as `bytes` converted a pass to failure but then escaped as an uncaught serialization `TypeError`; lane evidence writing now treats type and recursion serialization failures as typed write refusals.

Seventh, comparator artifact and canonical probe schema admission still used Python numeric equality in nested constants, so JSON `true` could masquerade as integer `1`, `false` as zero, and `1.0` as integer `1`. Runtime/registered/geometry/probe comparisons now use recursive exact-type equality, numeric readbacks use exact scalar types, and canonical probe contract schema versions and top-level keys are closed and exactly typed. No numerical tolerance, comparator measurement, valid finite row semantics, or outcome artifact is created or changed by these corrections.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D183 — Modal withdrawal coupling, explicit YAML key spellings and canonical runtime fact consistency close third-round residues

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

Independent exact-head verification probes of commit `a17db90ac06b81791744ec0c67eb74ed45ff2c9f` found three remaining admission residues. First, a bare YAML explicit key such as `? pairs_per_s` or `{? pairs_per_s}` is a key with a null value, but the scan still required a following colon; standard double-quoted backslash-newline continuations could also spell the same semantic key across lines. Those null-only and continuation forms are now included in the conservative YAML scan, which remains a lexical tripwire rather than a complete YAML parser. Second, withdrawal coupling accepted modal or partial wordings such as `hypothetically withdraws`, `conditionally withdraws` and `partially withdraws`, and object coordination could be implied by bare whitespace, a second verb, duplicate labels, or an explicit plural count inconsistent with its distinct labels. Only unqualified positive withdrawal language may excuse a hit; coordinated labels require explicit comma/conjunction structure, duplicate labels in the coupling sentence reject the excuse, and explicit two/three/four statement counts must agree with the distinct labels present. Legitimate rigid coordination and parenthesized conjunctions remain admitted. Third, canonical runtime corroboration could carry a wrong Python/glibc/system/machine fact beside an empty mismatch list, and the separate environment Python version need not match the canonical contract. Passing machine-class evidence now requires those corroboration facts and the environment Python version to be internally consistent with the exact canonical boundary, in addition to requiring an empty mismatch list. Fourth, CoTracker `track_metrics` admission is closed to its exact registered keys instead of ignoring unexpected or cyclic auxiliary members, iterative finite-JSON traversal rejects cyclic Python object graphs rather than treating a repeated object as harmless shared structure, and canonical probe descriptor shape admission restricts dtype, endianness, memory-order and NaN-rule strings to the declared descriptor vocabulary before exact contract comparison. Fifth, exact shape admission now runs on actual non-torch and torch probe readbacks before byte-lane comparison, so boolean/integer confusion or extra readback keys cannot pass through keys the comparator never inspects; probe-entry comparison itself uses recursive exact-type equality for nested input schemas rather than Python equality. Sixth, sentence punctuation does not launder a withdrawal reversal: a later direct negated-withdrawal or continued-validity construction for the exact label rejects singular and plural withdrawal excuses. This corrects D182's overbroad “any further exact-label reference” wording before reliance: legitimate corrections may cite their own retraction records, so mere re-citation is not itself a reversal; unqualified positive withdrawal prose plus a later direct reversal is not a completed withdrawal. Seventh, host-fingerprint admission rejects internally inconsistent CPU topology/homogeneity/kernel/Python facts, a canonical container marker whose well-shaped fields contradict the canonical image/platform/Python/glibc contract, and malformed repository digest names rather than accepting any nonempty lowercase digest prefix. Probe input schemas are finite acyclic JSON-shaped data before exact comparison. Eighth, machine-evidence in-memory JSON admission is itself total: cyclic objects are typed failures before fingerprint equality comparison, and shared acyclic objects are memoized rather than exponentially retraversed.

These are machinery controls only. They do not measure the corpus, execute comparator inference, change numerical inputs or tolerances, create outcome rows, or strengthen lexical validation into natural-language proof.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D184 — Full lane-record admission closes operational custody payload schemas

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry governs machinery validation and reproduction evidence only.

A post-D183 self-review probe showed that closing the top-level lane key sets was not enough: when a full passing byte or semantic record was admitted, operational custody fields such as input-tree status, RAFT preflight, input custody, command rows, protected fingerprints, semantic probe provenance and downstream consistency could be replaced by arbitrary strings without a machine-class schema failure. Full lane-record admission is now structural rather than key-name-only. Byte-lane pass evidence requires clean strict input-tree status, a postrun head that still matches the extracted source commit, checkpoint identity and byte count exactly equal to the registered RAFT pin before model construction, custody entries with safe sorted distinct paths, exact object/hash/mode/byte shapes and a recomputed input manifest digest, internally consistent protected-artifact fingerprint objects, exact byte-comparison success, no runtime refusals, and successful command rows with secret-free environment evidence and well-formed log custody. Semantic-lane pass evidence requires the same input/checkpoint custody plus committed-input contract provenance, exact probe/preflight provenance shapes, clean semantic comparison rows, downstream consistency and well-formed downstream byte-provenance rows. The same review closed three leaf-shape residues: future or merely intended withdrawal wording such as `will withdraw` or `plans to withdraw` is not a completed positive withdrawal; multiline or sequence-nested YAML explicit keys are included in the conservative null/key scan; and semantic lane provenance requires typed boundary statements, checked derived-spread markers, exact torch-probe component/input-schema shape and host fingerprints consistent with the lane start. Tuple-valued in-memory fingerprints remain admissible only because they are exact JSON-array representations before serialization. These controls validate evidence internal consistency; they do not prove host times, command outputs or measurements independently, and they do not alter numerical inputs, tolerances, measurements or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema; or the owner/maintainer rejects this machinery before merge, in which case reproduction evidence may not cite it. A weakening after evidence governed by this schema exists may not be applied retroactively.

## D185 — Contract-coupled semantic evidence, exact comparator typing and lexical/topology residuals close final verification findings

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry is append-only and governs machinery validation and reproduction evidence only.

Independent seventh-round verification showed that the immediately preceding repairs were real but incomplete. The final corrections are recorded here rather than by editing D184: semantic evidence must carry the exact governed semantic contract digest and canonical numerical-probe contract digest rather than merely well-formed hexadecimal digests; `scripts/canonical_numeric_probe_contract.json` is a custody-input blob; torch exact-probe mismatch rows must correspond to the actual readback against the pinned canonical reference with all non-output control fields exactly equal; copied artifact probe diagnostics must match their comparison-row sources byte for byte; semantic comparison side paths must be canonical absolute paths, distinct, and path-segment-bound to the artifact they claim to compare; tolerated movement/diagnostic rows must match the pinned semantic contract's patterns, exact tolerances/justifications and remain nonzero and inside tolerance. RAFT cache parent-chain custody is validated before an absent leaf can trigger acquisition, CPU topology value-set cardinality may not exceed the visible processor count, CRLF YAML explicit null/continuation spellings are scanned, and later direct withdrawal denial or rescission wording includes contractions, perfect-tense participles, label-first rescissions and direct same-sentence denials without an arbitrary short character window. A subsequent numeric/schema round showed that ordinary equality still laundered exact types in top-level comparator seed/frame/bootstrap registration and in producer-float outcome-row leaves; comparator recursive equality was not total on cyclic or shared acyclic in-memory inputs; semantic per-document spread recomputation admitted integer/boolean stand-ins for integer counts and floating spread values; and block-sequence forms inside explicit YAML keys could hide pilot field spellings. The final comparator audit therefore compares registered top-level constants with exact recursive type equality, uses a shape-validated cycle/memoization-safe recursive equality primitive, requires producer-float row leaves and wall-clock execution readbacks to read back as floating-point JSON values, exact-types nested asset/licence evidence leaves, exact-types derived spread/count consistency, applies exact numeric-type identity before quantized semantic tolerance comparison, uses exact recursive equality for protected-artifact numerical-runtime/torch-probe admission, and conservatively scans sequence-item explicit-key branches. These controls validate evidence and lexical internal consistency; they do not prove host times, command outputs or measurements independently, and they do not alter numerical inputs, tolerances, measurements or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema; or the owner/maintainer rejects this machinery before merge, in which case reproduction evidence may not cite it. A weakening after evidence governed by this schema exists may not be applied retroactively.

## D186 — Non-finite withdrawal wording, bare count coordination and exact duration leaf types close post-D185 residues

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. This entry is append-only and governs machinery validation and reproduction evidence only.

D185 is restored unchanged; these corrections are recorded here rather than by editing it. Post-D185 validation-gate verification showed that non-finite `to withdraw` or `to retract` wording, including past-tense intended/planned and future-in-the-past forms, could still masquerade as a completed withdrawal even though it expressed only an intention, plan or arrangement. The gate now rejects non-finite withdrawal/retraction infinitives inside the coupling sentence rather than enumerating only a few intent verbs. The same verification showed that a bare `Both` coordination marker could carry three distinct labels because the count-consistency check only ran when followed by a noun such as `statements`; bare explicit count markers now have to agree with the distinct labels present. A self-review of exact leaf typing also showed that byte/semantic lane duration evidence admitted integer encodings of producer time deltas; lane and command `duration_seconds` values must now read back as floating-point values because their producers are `time.monotonic()` deltas. These controls validate evidence and lexical internal consistency only; they do not prove host times, command outputs or measurements independently, do not strengthen lexical validation into natural-language proof, and do not alter numerical inputs, tolerances, measurements or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D187 — Exact licence-attestation typing, explicit-key subtree scanning, contradiction closure and the D186 duration-scope correction

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D186 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `c33b2a26ed4d1556658321238b46fd21cc24389d` showed remaining concrete machinery gaps. Pre-measurement licence-attestation custody now compares nested scope and upstream-evidence objects with exact recursive JSON type equality rather than Python equality, so integer/boolean or integer/float encodings cannot pass before measurement even though the later artifact audit already rejected them. Pilot-value scanning conservatively scans the indented subtree and same-line remainder of a block-style YAML explicit key, including verified anchored, tagged, same-line sequence, indentless sequence, bare-dash continuation, commented and block-scalar spellings of exact pilot field names; this remains a lexical tripwire, not a complete YAML parser. Withdrawal coupling now treats split non-finite infinitive forms such as `to formally withdraw` as non-completions, rejects matrix-clause denials such as `it is not the case that` a label is withdrawn, and requires subject-verb number agreement in the rigid label-coupled passive forms it excuses. Comma-separated parenthetical direct denials still invalidate an excuse. Semantic evidence may not simultaneously assert byte equality and carry nonzero movement or diagnostic difference rows for the same comparison row. Compatibility-equivalent Unicode spellings are normalized for the conservative pilot scan, and semantic derived-spread consistency now exact-types producer-float source leaves rather than accepting an internally uniform integer encoding merely because the recomputed aggregate is numerically unchanged.

D186's duration wording is corrected here rather than revised in place: the exact producer-float control applies where the closed lane schemas define `duration_seconds` fields — currently byte-lane lane and command timing readbacks. The closed semantic-lane schema at this head has no `duration_seconds` or command-row fields, so there is no semantic duration leaf to admit. If a later schema adds a producer timing leaf in either lane, it must exact-type as a JSON floating-point number rather than an integer or boolean encoding. These controls validate evidence and lexical internal consistency only; they do not prove host times, command outputs, licence permission or measurements independently, do not strengthen lexical validation into natural-language proof, and do not alter numerical inputs, tolerances, measurements or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D188 — Escape-aware pilot scanning, full-tree input custody closure, qualified-withdrawal rejection and unbounded direct-reversal invalidation

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D187 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `f37c6470426ac7bfac9302afc2eb59f3b974a6d6` showed four concrete machinery gaps. Flow-style YAML explicit keys could hide an exact pilot field when a comment, quoted scalar or nested collection put a closing bracket before the field; the conservative scanner now slices explicit keys while tracking quote, comment and bracket state rather than stopping at the first closing bracket. Standard JSON/YAML Unicode escape spellings of exact pilot figures and compatibility-equivalent field names also bypassed the scan because normalization happened before format-specific escape decoding; scan variants now decode those escape spellings conservatively, combine valid JSON UTF-16 surrogate pairs, and apply NFKC after decoding, including in figure text. Machine-class input-custody admission accepted an entry list that omitted a tracked input while continuing to name the tree containing it; admission now reconstructs the claimed regular-file-only Git tree object hierarchy from the custody entries under the declared object format, using Git tree ordering and content addressing, and rejects any mismatch with the claimed head tree. This reconstruction is internal-consistency custody validation, not independent proof of the host object database.

The same verification showed remaining withdrawal-gate contradictions. Nominal matrix denials, meta-statement falsehoods, direct nominal withdrawal denials, failure/refusal-to-withdraw wording, and direct verb-object denials with parentheticals, adverbs or object modifiers now invalidate a withdrawal excuse; negated or false matrix wording may not itself be reinterpreted as a fresh positive withdrawal merely because it quotes the withdrawal phrase. Qualified forms such as partial, provisional, tentative, temporary or in-part withdrawal are not completed withdrawals, and neither are subordinate conditional fragments or interrogatives. Never/neglect/avoidance wording and absent or missing withdrawal status also invalidate an excuse. A later direct reversal is evaluated without a fixed-radius forward blind spot; positive withdrawal still requires exact sentence-local coupling to the numbered label near the hit. These remain conservative lexical tripwires rather than natural-language proof, and they validate evidence custody only. They do not alter numerical inputs, tolerances, measurements, licence status or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D189 — Governed probe-contract pinning, exact-decimal semantic tolerance, bounded YAML scanning and withdrawal polarity/coordination repairs

2026-12-13. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D188 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `267e557fcdf8c73d43a384052f271cef1e82a97d` showed remaining concrete machinery gaps. The canonical numerical probe contract loader accepted shape-valid but unauthorized contract bytes because the contract's own digest governed its admission; loading now fails unless the bytes hash exactly to the governed pin `95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044`. Semantic machine-evidence admission also used the producer's binary-rounded movement field when deciding whether a quantized movement remained inside tolerance; admission now independently recomputes the exact `Decimal` difference and applies the same decimal ordering as the pinned semantic comparator. Neither control changes any measurement, probe expectation or tolerance byte.

The same verification showed that malformed bare label coordination such as `R4 R5 are withdrawn` could borrow the later label's locally well-formed auxiliary gap as a completed withdrawal. Subject-first withdrawal coupling now requires a rigid comma/conjunction label sequence and a non-negative institutional lead rather than mere adjacency. Negative determiners, subjects and inversion forms such as `No correction withdraws R5`, `Nobody withdrew R5`, `No one withdrew R5`, `Under no reading does this correction withdraw R5` and `No part of this correction withdraws R5` are not positive withdrawal forms. The closed active forms that may excuse a hit also require ordinary subject/verb number agreement, so malformed forms such as `this correction withdraw` or `we withdraws` are not completions; auxiliary passive forms likewise require number agreement and a withdrawal/retraction participle, so `R5 are withdrawn` and `R5 is withdraw` are not completions. Modal obligation/evidential forms such as `must withdraw` and `apparently withdraw` are not completed withdrawals. Active withdrawal must use a closed correction-voice actor shape, so reported or attributed speech such as `this correction says Alice withdraws R5` or `two statements say Alice withdrew R4 and R5` cannot launder an embedded positive verb as the correction's own completed withdrawal. Counted actor leads are closed-token noun phrases; malformed noun clusters and unlisted finite verbs are outside the positive forms. Later direct reversals now additionally cover negative subjects/inversions, modal negative passive forms, unwithdrawn/unretracted status, nominal or in-name-only withdrawal, incapacity to withdraw, bare continued-validity predicates such as `holds`, `stands`, `applies` and `persists`, and continued-in-force/effect wording. These remain lexical custody tripwires, not natural-language proof.

Pilot-value YAML scanning also remained incomplete and unbounded. A non-delimiting colon inside a valid plain explicit key such as `a:b pairs_per_s` incorrectly terminated the key slice, and a hash not preceded by separation whitespace was treated as a comment. The scanner now distinguishes delimiter colons more conservatively, treats only separation-preceded hashes as comments, and imposes per-slice and total explicit-key scan-work bounds that turn excess work into typed uninspectable-input failure rather than quadratic scanner cost. Raw PDF container bytes are no longer scanned as if they were rendered prose; the checked `pdftotext` text layer remains the PDF scan, so valid corrected ASCII PDFs are not failed by container syntax while absent, failed or empty extraction remains fail-closed. In-memory machine-evidence JSON admission and the canonical numerical probe JSON shape validator now use memoized object heights so shared acyclic references cannot mask deep occurrence-depth violations, and container subclasses are not exact custody JSON values. These controls validate evidence and lexical internal consistency only; they do not prove host times, command outputs, licence permission or measurements independently and do not alter numerical inputs, tolerances, measurements or scientific scope.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D190 — Exact scalar/container typing, render-invisible scan variants, completion polarity and CPU cardinality close post-D189 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D189 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `6656d78d7d7dcd82da1334c2afb2792a60ddb7ac` showed that exact in-memory custody admission still had subclass/equality holes: string subclasses could masquerade as scalar JSON leaves and override equality, canonical probe schema positions accepted dictionary/list subclasses, and commit/tree consistency used ordinary equality. Scalar strings, object keys and schema-critical containers now require exact builtin types, and source/input-custody identity comparisons require exact string type as well as equality. Host CPU topology admission now also applies the visible-processor cardinality bound to distinct model-name value lists. These controls validate internal evidence consistency only; they do not prove host identity independently.

The same verification showed remaining validation-gate evasions. Bare imperative/base forms such as `Withdraw R5` are not completed correction withdrawals; quotation-initial withdrawal sentences are not accepted as the correction's own voice; passive pronoun leads require correct auxiliary pairing, including `I am/was` rather than `I is`; and auxiliary plus base-verb forms such as `we are withdraw` are malformed rather than completions. Later reversal invalidation now covers actor-first modal incapacity/negative forms, leaving the exact claim in force/standing/operative, pending or yet-to-be withdrawal, in-name-only withdrawal, `at no point`/`nowhere` inversion, claim endurance/persistence, operative validity, and adjective-modified mechanism/claim continued-validity wording. These remain lexical custody tripwires, not natural-language proof.

Pilot and retraction scanning now use conservative render-invisible scan variants in addition to Unicode normalization: HTML comments/tags, non-rendered script/style/template element content, simple hidden/`display:none`/`visibility:hidden` element content, empty inline links, inline images, and Markdown emphasis asterisks do not contribute rendered prose characters and therefore may not split an otherwise visible withdrawn wording or pilot figure. Key scanning strips decoded invisible control characters while preserving raw NUL bytes as parser-boundary evidence, so a valid JSON `\u0002` escape cannot hide a pilot field spelling. This is conservative lexical detection, not a complete Markdown/HTML renderer; external or complex CSS visibility and full browser layout remain outside the lexical gate.

Canonical `main` independently added a documentation decision numbered D174 while this pre-merge branch carried its own not-yet-canonical D174-D188 sequence. The merge resolution preserved the canonical main entry as D174 and shifted the pre-merge issue-40 entries upward by one rather than creating duplicate decision identifiers; no canonical entry was edited. This renumbering is integration custody only and does not alter any control, evidence, tolerance or measurement.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D191 — Command-log identity, exact comparator JSON admission, parser-boundary controls and withdrawal polarity close post-D190 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D190 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `5ce230124404e965cc90bb1189154afc77553651` showed remaining concrete machinery gaps. Byte-lane command-log custody now treats one log path as one byte identity across both streams and across rows: the same path may not carry different byte counts or digests, and a zero-byte log must carry the unique SHA256 of empty bytes. Comparator pre-write artifact admission now requires exact builtin recursive JSON object, array, key and scalar types before schema equality or serialization, so subclassed containers, keys or strings cannot satisfy the in-memory schema while serializing to different artifact bytes. These are internal evidence-admission controls only; they do not independently prove command output or comparator measurement.

Pilot and retraction scanning now handles additional basic syntax boundaries instead of silently clearing visible or semantically present spellings: valid HTML tags may contain quoted `>` bytes in attributes; malformed Markdown image openers and unclosed Markdown comment openers do not erase later visible prose; nonempty inline/reference link text, code-span contents and simple strikethrough contents remain visible while their destinations or markup characters do not split exact wording; compact YAML flow-sequence explicit keys beginning after `[` are scanned; standard JSON/YAML short control escapes are decoded beside numeric Unicode escape spellings; decoded control-use characters are stripped for machine-key scanning; and raw NUL bytes in structured or binary-looking parser inputs are parser-boundary evidence rather than silent clearance. The scanner remains a conservative lexical tripwire, not a complete YAML parser, Markdown renderer, HTML renderer, CSS/layout engine or natural-language proof; complex nested markup, external CSS visibility, malformed input outside the bounded lexical forms and opaque non-UTF8 binary bytes remain documented residual limitations.

Withdrawal custody also closes the verified polarity and reversal gaps. Coherent subject-first finite standing forms such as an exact label followed by `does not stand`, coordinated labels followed by `do not stand`, or an exact label followed by `did not survive` may be positive withdrawal forms with singular/plural agreement; malformed actor-first uses of those phrases are not completions. Counted plural correction subjects may use the corresponding plural or invariant standing forms only when the explicit label count agrees. The irregular past form `withdrew` participates in withdrawal-denial scanning, so matrix and meta-statement denials invalidate an excuse. Later direct reversal invalidation now includes continued applicability, standing or validity; leaving the label standing; nominal, void, invalid and in-name-only withdrawals; unlabelled pending, ineffective or never-effective withdrawal wording; possessive withdrawal-pending wording; remaining subject to future withdrawal; modal future and scheduled withdrawal; and nominal incapacity for withdrawal. Counted actor-first standing forms also require explicit label punctuation rather than treating the label as a direct object of an intransitive verb. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D192 — Render/parser custody, YAML aliases, canonical-probe exact typing, contract custody cross-binding and withdrawal contradiction closure close post-D191 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D191 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `2e4725b04b77ad20a6f5948af45554029a72e368` showed remaining concrete machinery gaps. Canonical numerical probe admission now requires exact builtin string key types before key-set equality, so a subclassed key physically serializing as an unexpected name while laundering equality cannot satisfy the declared entry or descriptor key sets, and digest leaves require exact builtin strings rather than `isinstance` subclasses. Semantic lane admission now cross-binds input-custody SHA256 entries for `scripts/semantic_reproduction_contract.json` and `scripts/canonical_numeric_probe_contract.json` to the governed pins simultaneously asserted in the report and torch preflight, so a record may not assert the pinned contract while recording different committed-input bytes at the contract's own path.

Pilot and retraction scanning closes additional render/parser boundaries. HTML processing-instruction, declaration and CDATA-like spellings are bogus comments in rendering and no longer split visible figures or retracted wording; unclosed openers remain literal visible text under the unclosed-comment rule. Inline-style hidden detection strips CSS comments and decodes CSS hexadecimal escapes before matching `display:none` or `visibility:hidden`. Underscore emphasis delimiters in valid flanking positions are formatting rather than prose, while intra-word underscores remain literal characters; Markdown backslash escapes before ASCII punctuation render the punctuation literally. Because YAML and CSS backslash escape namespaces collide lexically, figure scanning unions escape-expanded and unexpanded variants. Retraction scanning now applies NFKC compatibility normalization just as pilot scanning does, so ligature spellings of retracted wording are scanned. Simple YAML anchor/alias scalar spellings are lexically expanded so an aliased key carrying a semantically exact forbidden field remains inside the tripwire; anchored collections, quoted anchor scalars and merge keys remain documented residual parser boundaries, and the scanner remains a conservative lexical tripwire rather than a complete YAML parser, Markdown renderer, HTML renderer, CSS engine or natural-language proof.

Withdrawal custody closes the verified completion and contradiction gaps. Passive pronoun/author leads such as `It is withdrawn: R5` or `We are withdrawn (R5)` are ambiguous rather than closed correction voice and no longer excuse a hit, while the attested `this/that is` passive and first-person forms remain accepted. A bare cardinal count without a content noun is not a closed counted noun phrase, and inverted head-noun clusters such as `Two statements correction:` are malformed rather than completions; legitimate counted forms including `both` and `two correction statements` remain accepted. Later direct reversal invalidation now additionally covers `remains/continues not yet withdrawn` forms, negative-subject label-first denials such as `No part of R5 is withdrawn`, inverted comma denials such as `Withdrawn, R5 is not`, `partly`/`in part`/`essentially` withdrawal qualifications, unpossessed and possessive `in name only` withdrawal wording, remaining subject to future withdrawal, and continued or still-standing wording. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D193 — Exact hidden-attribute parsing, foreign-content CDATA, counted-lead copula discipline, impossible-path rejection, parent-symlink custody and append-only disclosure close post-D192 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D192 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `cd49a78b1b15d803771cb0b9568766d66d023bfa` showed remaining concrete machinery gaps. Hidden-element classification no longer regexes raw tag bytes: tags are lexed into attribute name/value pairs, only the exact boolean `hidden` attribute counts as boolean-hidden, only the real `style` attribute is parsed as CSS declarations, and `display`/`visibility` must be exact declaration property names with `none`/`hidden` values after CSS comment stripping and escape decoding. Visible forms a browser renders — `data-hidden`, `aria-hidden`, `class="hidden"`, unknown properties such as `xdisplay`, and non-hiding values such as `font-family:hidden` — therefore remain inside the scan rather than erasing published text. Hidden-element close matching now counts nested same-name open tags and lexes inner tags with their quoted attributes, so a nested hidden pair or close-tag bytes inside a descendant quoted attribute cannot expose hidden trailing content as visible. Inside SVG foreign content a CDATA section is real rendered text and its content is scanned, while outside foreign content the same bytes remain a bogus comment.

Withdrawal custody closes the verified completion and contradiction gaps. Inversion denials such as `Nowhere is R5 withdrawn` and `At no point is R5 withdrawn` invalidate a prior excuse in either label/verb order. Nominal incapacity or impossibility of the withdrawal itself — `the withdrawal of R5 cannot occur`, `is impossible`, `is incapable of occurring` — invalidates, as do unlabelled modal or incapacity forms such as `the withdrawal cannot take effect`, `will not take effect` or `is incapable of taking effect`. Counted leads strip at most one trailing copula only when that copula is the passive auxiliary adjacent to the participle, never inside rigid subject coupling, so malformed forms such as `Two things is R4 and R5 are withdrawn` or `Two statements above are R4 and R5 are withdrawn` no longer borrow the well-formed tail; copula tokens are removed from the counted-actor inventory entirely. Leading-article plural agreement is enforced, so `The two statements is withdrawn: R4 and R5` is malformed rather than a completion. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

Source and format custody close further gaps. Machine-class input custody rejects pathnames containing NUL or unpaired surrogates as typed validation failures before tree reconstruction, because NUL cannot appear in a Git tree filename and lone surrogates cannot encode to filesystem bytes; reconstruction itself returns typed failure rather than raising. `_tracked_regular_bytes` now lstats every parent component from the repository root, so a symlinked parent directory cannot substitute mutable bytes outside the committed tree. The pilot-value gate scans extracted PDF text layers with the same fail-closed pdftotext discipline as the retraction gate rather than clearing known binary suffixes unexamined. Valid tagged YAML anchor spellings such as `&p !!str pairs_per_s` participate in anchor/alias expansion. YAML explicit-key scanning and HTML tag lexing are near-linear: fully contained explicit-key slices and subtrees are not rescanned, and tag lookahead is bounded so unclosed openers cannot force quadratic rescanning. The scanner remains a conservative lexical tripwire, not a complete YAML parser, Markdown renderer, HTML renderer, CSS/layout engine or natural-language proof.

This entry also records an append-only custody defect in this branch's own history rather than concealing it. During the main-merge resolution disclosed in D190, the pre-merge entries then numbered D175-D188 were shifted upward by one identifier and their internal cross-references (for example `D186 is not edited`) were renumbered to match. No canonical main entry was edited, the shift was disclosed in D190's text at the time, and the entries were pre-merge rather than canonical. The renumbering nevertheless edited the committed bodies of existing entries, contrary to the append-only custody model this log asserts. The correction is disclosure, not further editing: identifiers as they stand at this entry are frozen, no entry is renumbered or revised again, and any future correction is a new dated entry.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D194 — CSS cascade order, foreign-content tree construction, PDF text-layer refusal, hyphen scan unification, linear YAML scanning and modal-adverb withdrawal closure close post-D193 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D193 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `914cf3b264e6709a022a45095194323b49d86da8` showed remaining concrete machinery gaps. Inline-style cascade now follows browser order: declarations are split respecting quoted CSS strings so a `;` or `:` inside `content:'...'` is string content rather than a hiding declaration; each property's cascaded value is importance-aware, with `!important` outranking normal declarations regardless of order and last-declaration-wins inside one importance level, so `display:none; display:block` renders visible and stays scanned while `display:none!important; display:block` hides; `visibility:collapse` hides like `hidden`; duplicate HTML attributes keep the first occurrence per HTML parsing rather than the union. A `visibility:hidden` element whose content carries any descendant visibility declaration is scanned as visible because the lexical scan cannot resolve the override cascade. Hidden `<p>` elements end before block-level start tags, approximating HTML tree construction auto-closing, and tag-shaped openers that cannot lex inside the bounded lookahead end hidden content rather than dropping trailing visible bytes.

Format custody closes further gaps. The pilot gate's PDF scan now refuses an empty extracted text layer with the same fail-closed discipline as the retraction gate, and both gates scan a hyphen-joining variant (`pixel-\nlevel` reconstructs visible `pixel-level`) beside the dehyphenated variant. Continuous Unicode hyphen spellings (U+2010 through U+2015, U+2212, U+2043) fold to ASCII hyphens in pilot and retraction scan variants, closing ligature-class spelling evasion NFKC does not cover. YAML anchor names beyond the scanner's bounded spelling raise typed parser-boundary failures rather than silently clearing. YAML explicit-key scanning conservatively treats every `?` as a potential explicit-key opener and scans a bounded window after it, merging overlapping windows first, so repeated openers cost linear rather than quadratic time and plain content after a question mark over-detects rather than silently clearing.

Withdrawal custody closes the verified modal-adverb gap: bounded ordinary adverbs inside modal incapacity and ineffectiveness reversals (`cannot possibly occur`, `cannot ever occur`, `is simply impossible`, `cannot possibly take effect`, `incapable of ever taking effect`) invalidate a prior excuse in both labelled nominal and unlabelled forms. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D195 — CSS string escapes, comment termination and invalid-declaration dropping, ancestor-implied inline closure, unbounded explicit-key windows, extended withdrawal reversal families and typed huge-integer custody close post-D194 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D194 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `ff92ca3f41fd954ace62ff5daa75f36c538cef90` showed the D194 repair was incomplete at adjacent boundaries. CSS scanning now models backslash escapes inside strings, so a `\'` or `\"` is string content rather than a delimiter; unclosed comments extend to end-of-input as browsers tokenize them; and display/visibility declarations whose values are not valid CSS keywords are dropped like browser parse errors instead of cascading over valid earlier declarations. Hidden-content scanning ends at ancestor end tags that imply inline-element closure under HTML tree construction, so trailing visible bytes are scanned; a genuinely unmatched end tag a browser would ignore over-detects instead, which is the documented fail-closed residual. YAML explicit-key scanning windows now run to end of input and merge, keeping total work linear while no valid explicit key, however long, can place a pilot field beyond the scan. Both PDF gates reconstruct end-of-line hyphenation for U+2212 and U+2043 in addition to the earlier hyphen families.

Withdrawal custody closes the verified adjacent families: comma-parenthetical adverbs (`cannot, however, occur`, `is, simply, impossible`) scan through a commaless variant alongside the original; modal incapacity extends to `cannot be carried out`, `incapable of completion` and `is without effect`; bounded adverb slots widen; active rescission verbs (`rescinds`, `reverses`, `cancels`, `undoes`, `unwithdraws`, `unretracts`) coupled to the exact label invalidate a prior excuse while a rescission of a different label does not corrupt it; and matrix that-clause falsehood (`That R5 is withdrawn is false`) contradicts the positive excuse. Machine semantic-movement admission rejects huge JSON-representable integers as typed validation failures rather than raising uncaught `OverflowError` on hosts whose `math.isfinite` converts through float. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D196 — String-aware CSS comment tokenization, typed huge-duration custody, unmatched-end-tag closure at any inner depth, multiline anchor scalars, direct-occurrence and scheduled-withdrawal reversal closure close post-D195 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D195 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `ed7b0e03d6d375d83b3f94aa462a824d559f53bd` showed the D195 repair was incomplete at adjacent boundaries. CSS comment stripping is now unified with quote-aware declaration tokenization in one pass, so `/*` inside a quoted string is string content rather than a comment opener while real comments still strip and unclosed comments extend to end-of-input. Hidden-content scanning ends at any end tag with no matching open element inside the hidden content regardless of unclosed inline descendants, approximating browser tree construction popping all intervening inline elements at an ancestor close; end tags a browser would ignore over-detect instead, the documented fail-closed residual. YAML anchor scalars broken onto the following indented line expand at alias spellings like inline scalars. Machine byte-lane admission treats huge finite command durations as typed span-consistency failures rather than raising uncaught `OverflowError` in `timedelta` conversion.

Withdrawal custody closes the verified adjacent families: modal-incapacity adverb gaps become unbounded within one sentence with comma tolerance, so no adverb chain length can move a reversal past the slot boundary into silence; nominal scheduled forms (`withdrawal of R5 is scheduled`, `scheduled for later`); `is`/`continues` copula variants of subject-to-future withdrawal; and direct negative occurrence wording (`did not occur`, `never happened`, `has not occurred`, `was never completed`, `did not go through`, `did not take place`, `is without force`) invalidate a prior positive excuse. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D197 — Cross-scope render-format separation, CSS bad strings and display grammar, form-feed attribute lexing, Markdown code literalness, implicit list/definition closure, tagged multiline anchors and bare completion negatives close post-D196 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D196 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `55bb7ebe443ae8fb343410641a7021d9ea2eb7e0` showed the D196 repair was incomplete at adjacent boundaries, including one cross-scope amplification. Rendered-markup expansion now applies only where markup is actually interpreted by a rendering consumer: JSON, JSONL, YAML, CSV, TSV, binary-looking suffixes and extracted PDF text scan raw, so a `<span hidden>` spelling inside one data string value can never erase neighboring keys or figures from the scan, while Markdown and HTML surfaces keep the render model. CSS tokenization models bad-string termination at unescaped newlines (with backslash-newline continuation preserved per CSS), so a newline inside a string drops its declaration like a browser parse error while following declarations still cascade; multi-keyword `display` values follow CSS display grammar rather than a free keyword set, so invalid combinations such as `block inline` drop at parse time and cannot override a valid earlier `display:none`. Form feed is HTML attribute whitespace. Markdown code spans, fenced code blocks and indented code copy their bytes as literal visible text before any HTML interpretation, so markup spellings inside them are scanned as the literal text a renderer shows. HTML implicit end tags close hidden list, definition, option and table cell/row elements before their sibling start tags when no intervening non-inline element is open, approximating the tree-construction rules browsers apply. YAML multiline anchor scalars tolerate comments on the anchor line, blank or comment gap lines, and tags on the scalar line itself. Modal-incapacity adverb chains are unbounded in both slots within one sentence, and bare or passive completion negatives (`never finalized`, `never completed`, `did not finalize`, `is not yet complete`, `has not been completed`, `is not in force`, `fails to occur`) invalidate a prior positive withdrawal excuse. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D198 — Render-scope separation completed across both gates, faithful tree-construction scope rules, foster parenting, block-scalar and quoted anchors, structural polarity-field reversal closure, and metered YAML scan costs close post-D197 residues

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created. D197 is not edited; this later entry corrects and supplements it.

Independent exact-head verification of `cd11f1d293b77fe16a537b5c04f613a7e623cca9` showed the D197 repair was incomplete at adjacent boundaries. Render expansion is now scoped to genuinely markup-interpreted suffixes in both custody gates: Markdown and HTML surfaces keep the render model, while source files, plain text, extensionless files, JSON/YAML/CSV/TSV data formats and extracted PDF text scan raw, so pseudo-markup bytes inside a non-rendered surface can neither erase nor join literal content. Hidden-content scanning implements the tree-construction scope check faithfully: implicit sibling closures for list, definition, option, table-cell and button elements are not blocked by intervening address/div/p or inline formatting elements, matching browser behavior; nested anchors, buttons and `nobr` close their hidden ancestors per the adoption-agency direction; nested `select` closes the outer select; and character content appearing directly inside table structure rather than a cell or caption is foster-parented outside the hidden element, while text inside `select` outside its options is scanned as visible. YAML anchor expansion covers block-scalar headers (`>-`, `|-` with comments) and double-quoted scalars with backslash-newline continuations, reconstructing the exact decoded scalar at alias spellings.

Withdrawal contradiction closure becomes structural rather than enumerative within the closed occurrence/completion/effectiveness semantic field: any sentence carrying withdrawal vocabulary together with a polarity token (negation, incapacity, pendency, nullity, scheduling) and an occurrence-field token (occurrence, completion, effect, force, standing) contradicts the completed-withdrawal excuse regardless of grammatical arrangement, closing present-tense, adjectival and comma-parenthetical spellings as a class; affirmative continuations (`survives`, `remains in full force`) and nullity predicates (`lacks`, `devoid of`) invalidate, while legitimate negations of anything other than the withdrawal's own occurrence or effect remain excusable. YAML block explicit-key scanning no longer copies the tail of the line list per opener and skips subtrees already contained in an outer walk, so repeated openers cost linear rather than quadratic time. These remain lexical custody tripwires rather than natural-language proof, and unclear forms fail closed.

**Reverses if:** a later dated pre-measurement decision replaces these controls with a formally stronger evidence schema, parser, coupling rule or validator; or the owner/maintainer rejects this machinery before merge, in which case validation or reproduction evidence may not cite it. A weakening after evidence governed by these controls exists may not be applied retroactively.

## D199 — Render-scope forwarding, rawtext elements, void elements, depth-aware visibility overrides, tagged/CRLF YAML anchors, and direct nullity/futurity reversal closure

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created.

D198 verification (`e5a2594`) failed with narrower defects in the same closure families. This entry records the repairs, each with regression coverage in `tests/test_pilot_value_gate.py` and `tests/test_retracted_claims_gate.py`:

1. **`retracted_hits` dropped the caller's `render_markup` argument** — the raw-scanning contract for JSON/YAML/CSV/source/plain-text/PDF surfaces was silently routed through the render pipeline. The argument is now forwarded. This is the round's most direct custody defect: pseudo-markup inside a raw data surface could erase literal withdrawn wording from the scan.
2. **HTML rawtext elements never nest** — `<script>` and `<style>` content is raw character data in a browser and the first matching end tag closes the element regardless of tag-shaped bytes inside; the scanner now implements this rather than same-name depth counting.
3. **Nested `<select>`/`<table>` tree construction** — a nested same-name start tag closes the outer element under the scope check (and a table legally nested inside a cell correctly stays hidden).
4. **Void elements** (`br`, `img`, `hr`, `input`, ...) neither nest nor block implicit sibling closure; they no longer enter the open-element stack.
5. **Depth-aware visibility-override probing** — a `visibility:visible` descendant after an early nested close is no longer truncated by the textual first-close probe; the region is computed after the depth-aware scan.
6. **`inline-table`/`ruby` display keywords** are valid CSS and can override `display:none`.
7. **Tagged and CRLF YAML anchors** — optional tags before block/quoted anchored scalars and CRLF quoted continuations now decode to the exact key, matching PyYAML semantics.
8. **Direct nullity/futurity reversal closure** — `has no effect`/`of no effect`/`inoperative`/`void` nullity forms, modal contractions (`couldn't`/`can't`/`wouldn't`), and affirmative futurity/scheduling (`will occur`, `is planned`, `is to occur`, `scheduled for later`) are structurally inconsistent with a completed withdrawal and invalidate regardless of arrangement. The bare determiner `no` was tested and rejected as polarity vocabulary: combined with pronoun referents it produced a false positive on legitimate COVERAGE.md prose (`happens with no discontinuity`), so nullity is coupled to the effect/force field in one phrase instead. The reversal closure remains a conservative fail-closed tripwire, not a grammar proof.

Reversal clause: if any of these repairs is shown to reject legitimate rendered/raw content that browsers or YAML parsers treat as visible/literal, or to miss a valid spelling of hidden/erased content, the responsible mechanism is corrected in a new dated entry; this entry is never edited.


## D200 — Entity/markup ordering, CSS comment tokenization, foreign-content hidden semantics, rawtext visibility, uncounted plurals, and Linux extraction path bounds

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created.

D199 verification (`5ce0cf8`) failed with narrower defects; byte reproduction and semantic replication both passed at that head. This entry records the repairs, each with regression coverage:

1. **Entity decoding order** — `&lt;span hidden&gt;` renders as literal visible text in a browser and never forms tag structure; both custody scanners now scan markup before decoding entities rather than re-tokenizing decoded bytes as live markup. Image alt bytes stay invisible formatting structure: attacker-arranged alt text cannot break the rejoined scan of surrounding prose, and a successfully rendered image shows no alt text.
2. **CSS comments split tokens** — a comment inside a declaration produces no token in a browser, so `display:n/**/one` is two invalid idents, not `none`; comments now emit a token separator in the declaration tokenizer rather than joining surrounding bytes.
3. **Markdown autolinks** — `<https://host/7.568>` renders as a link whose visible text is the URI itself; the URI bytes now contribute to the scan.
4. **The boolean hidden attribute cascades** — it is user-agent `display:none`, so a valid inline display value overrides it (`<span hidden style="display:block">` is visible), and it is HTML-only semantics: SVG/MathML foreign content (`<svg hidden>`, `<math hidden>`, `<foreignObject hidden>`) renders visible because the attribute is undefined there, while genuine CSS display/visibility declarations still apply inside foreign content.
5. **Visible rawtext/RCDATA** — `xmp`/`plaintext` rawtext and `textarea`/`title` RCDATA content is literal visible text, never live markup; `xmp`/`plaintext`/`listing` join the hidden-paragraph breakers.
6. **`several` removed from counted withdrawal leads** — an uncounted plural cannot reconcile cardinality, so `Several statements withdraw R5` fails closed instead of excusing.
6b. **Direct nominal/pronominal contradictions** — `The withdrawal is not valid` (valid joins the occurrence field), `No such withdrawal occurred`, a directly negated withdrawal verb (`it is not withdrawn`), and bare negative ellipses (`Actually it does not.`) invalidate a completed-withdrawal excuse.
7. **Linux extraction path bounds** — custody paths are bounded by a conservative PATH_MAX reserve (3900 bytes) and NAME_MAX (255 bytes per component), because an admitted custody path that cannot be opened as the extraction target on the mandated host describes an impossible successful execution.
8. **Decision-index regeneration** — D199's committed index row was stale at its own head (validation of the final tree raced the index regeneration); consistency is now verified immediately before commit.

Verified non-finding: the shared-acyclic-object depth memoization claim (one lane's B4) was directly probed at multiple logical depths and traversal orders; verdicts are order-independent and consistent at equal logical expansion depths, so the memoized height propagation enforces the stated boundary and no repair was made.

Reversal clause: if any repair is shown to reject legitimate browser-visible or parser-valid content, or to miss a valid concealment spelling, the responsible mechanism is corrected in a new dated entry; this entry is never edited.

## D201 — Date-line convention, heading/table-section/inner tree construction, rawtext end-tag exactness, attribute entity decoding, simple CSS escapes, generalized autolinks, copular contractions, and discourse adverbs

2026-12-14. **Engineering/evidence-custody correction before any comparator measurement, corpus access, licence acceptance, endpoint spend or new scientific outcome.** No frozen pre-registration text, historical measured value, tolerance, seed, artifact byte, paper source, retraction entry, owner decision or exposure claim is edited or created.

D200 verification (`d25626f`) failed with seven blocker families; byte reproduction and semantic replication had passed at D199's head. Repairs, each with regression coverage:

1. **Decision-index consistency made structural** — the root cause was not a race but the date format: `decision_index.py` derives dates only from bare `YYYY-MM-DD.` body lines, falling back to `git log -S` otherwise, and the fallback is chicken-and-egg for an entry committed together with its index row. D199/D200 now carry conventional bare date lines, and a regression test requires every entry to carry one so the git fallback is never load-bearing. The in-place format correction of those two unmerged in-flight entries is disclosed here; no substance, historical value or earlier entry is revised.
2. **Tree construction extended** — headings close sibling headings, `tbody`/`thead`/`tfoot` close sibling sections, and start tags inside hidden content implicitly close open elements of their closure class (`<button>` inside `<button>`), so a stale open element cannot keep visible siblings hidden in the scan.
3. **Rawtext end-tag exactness** — `<xmp>`/`<textarea>`/`<title>` content ends only at a true end tag; `</xmpx` is literal text, as in a browser.
4. **Attribute character references** — HTML entities in attribute values are decoded before CSS classification (`display:&#110;one` is `display:none`).
5. **Simple CSS escapes** — a backslash before a non-hex non-newline character escapes that character (`\none` is `none`).
6. **Generalized autolinks** — any valid scheme (`<ab:7.568>`) and email autolinks contribute their visible label text, not just http/https/ftp.
7. **Copular contractions and discourse adverbs** — `isn't`/`wasn't`/`-n't` contractions carry negation in the polarity vocabulary and negated-withdrawal-verb closure (`it isn't withdrawn`, `isn't effective`), and a short comma-terminated leading discourse clause (`In fact,`, `However,`) no longer launders bare negative ellipses or pronominal referents.

Reversal clause: if any repair is shown to reject legitimate browser-visible or parser-valid content, or to miss a valid concealment spelling, the responsible mechanism is corrected in a new dated entry; this entry is never edited.
