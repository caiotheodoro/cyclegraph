# Coverage

What cyclegraph measures, and — the half that matters — what it does not.

Written in the **standards' own vocabulary**, not this project's. Stating a coverage gap in
categories we invented would let us define the gap out of existence. The rows below are the
input variables of the ACGIH TLV for Hand Activity Level and of the Strain Index, in their
order, because those are the instruments a reader will compare this against.

Claims about what a standard contains carry `[V]` when the primary or a peer-reviewed
reproduction of it was opened, and `[S]` with a reason when not. `docs/SURVEY.md` S3 records
what was opened on 2026-09-05.

## ACGIH TLV for Hand Activity Level `[V]`

Inputs and definitions from Radwin et al. 2015, which reproduces the ACGIH 2001 look-up table
and the TLV's operational definitions of exertion and recovery (`docs/SURVEY.md` S3). The
ACGIH document itself was not purchased; the reproduction is peer-reviewed and cites it.

The TLV is a two-axis criterion: Hand Activity Level against Normalized Peak Force.

| Input | Status | Why |
|---|---|---|
| **Exertion frequency** | **Observable.** | Recovered spectrally from the per-frame manipulation series. H2 tests it against transition-counting. Bounded above by Nyquist at the 4 Hz analysis rate — 120 exertions/min. |
| **Duty cycle** | **Observable.** | The fraction of scored frames labelled as manipulating. This is the input the whole project turns on: it is what the vendor already publishes, under a different name. |
| **Hand speed** | **Observable, as a proxy.** | Not a TLV input, but the input of the published speed–duty-cycle HAL equation (Akkas 2015). RMS residual optical flow inside detected hand boxes, scaled by hand breadth. Carries `docs/RED-TEAM.md` A11, A14, A15. |
| **Hand Activity Level (0–10)** | **Derived.** | From (frequency, duty cycle) by Radwin 2015 eq. 3, or from (hand speed, duty cycle) by Akkas 2015. Both are regression fits to the ACGIH table with published residuals; `scale_rev` names which. `docs/DECISIONS.md` D013. |
| **Normalized Peak Force (0–10)** | **Unobservable. Full stop.** | Force cannot be read from a monocular image of a hand. It is never imputed. `HALScore.force_axis` is `null` on every record with a reason string. |
| **The TLV itself** | **Never evaluated.** | The criterion is a curve in the (HAL, force) plane. With one axis absent, no point can be placed on it. `tlv_evaluable` is `false` on every record in v1. |

**So: one axis of two.** Any summary of this project claiming it "applies the TLV" is wrong,
and this table exists to make that hard to do by accident.

## Strain Index `[S]` — Moore & Garg 1995 not opened; the six variables are as named in every secondary source and nothing here depends on their exact definitions, because five of six are marked unobservable regardless

| Task variable | Status | Why |
|---|---|---|
| **Intensity of exertion** | **Unobservable.** | A force judgement. Same wall as Normalized Peak Force. |
| **Duration of exertion per cycle** | **Unobservable.** | Requires locating cycle boundaries. `docs/RUBRIC.md` refuses to locate them: any boundary would be inferred from the same signal whose period is being estimated. cyclegraph reports rates, never per-cycle quantities. |
| **Efforts per minute** | **Observable.** | This is exertion frequency in other units. |
| **Hand/wrist posture** | **Partially observable, not attempted in v1.** | Wrist deviation is in principle recoverable from egocentric hand pose. It needs a pose estimator on fisheye imagery, which vision foundation models handle badly `[S]`, and it is out of scope. Named here so its absence is a decision rather than an oversight. |
| **Speed of work** | **Not attempted.** | A subjective observer rating with no video-derivable definition this project is willing to invent. |
| **Duration of task per day** | **Unobservable.** | The corpus has clips, not shifts. Mean ~7 hours per worker is published for the 100K release (`../vernier/docs/ETHICS.md`), but nothing links clips into a working day. |

**One of six.**

## OCRA `[S]` — not opened; listed only to say it is not attempted

Not attempted at all. It requires recovery periods, additional factors and daily duration —
none reconstructible from a clip corpus with no shift structure. Listed so that the reader
who knows the field can see it was considered.

## A gap that is not about the instrument

**The primary detector's weights cannot be obtained.** 100DOH's two published checkpoints both
return 404 from the Google Drive links its paper and repository give, no mirror was found, and
the repository still advertises them without a deprecation notice (`docs/DECISIONS.md` D037).
The code builds and the training description is still `[V]`; the model those claims describe is
not downloadable.

This is listed here rather than in the red team because it is not an attack on a finding — it
is a hole in what `docs/REPRODUCTION.md` promises. A stranger cannot re-run the speed path as
specified, and that is true regardless of which detector this project ends up using or what
the numbers turn out to be.

## Within what is measured, what is and is not tested

<!-- coverage-status:start -->
The registered-claim table below is regenerated from `MEASUREMENT_CARD.json`; the card,
not this table, is the machine-readable record. `Not tested` means no registered evidence
has been taken yet. Pilot verdicts are not corpus measurements. For an untested claim the
evidence column is the registered output path, not a claim that the file exists.

| Claim ID | Plain-language claim | State | Evidence path |
|---|---|---|---|
| `H1` | Duty cycle belongs to the clip, not to the labelling tool | **Not tested** | `results/pilot/h1.json` |
| `H1a` | Independent label sources give the same duty cycle on the same clips | **Not tested** | `results/pilot/h1a.json` |
| `H1b` | Low and high sampling rates give the same duty cycle | **Holds in the pilot** | `results/pilot/h1b.json` |
| `H2` | Exertion frequency can be measured without first segmenting exertions | **Failed in the pilot** | `results/pilot/h2.json` |
| `H2a` | Spectral frequency and transition counting agree where both resolve | **Failed in the pilot** | `results/pilot/h2a.json` |
| `H2b` | Enough clips have a clear dominant cycle | **Holds in the pilot** | `results/pilot/h2b.json` |
| `H2c` | Hands are detected often enough and flow fails rarely enough | **Holds in the pilot** | `results/pilot/h2c.json` |
| `H3` | The measured-draw median HAL falls within the comparison cohort's range | **Not tested** | `results/h3_plausibility.json` |
| `H4` | More exposure variation sits between sites than between people within a site | **Not tested** | `results/h4_variance.json` |
| `H5` | Clips are clustered enough that treating them as independent would understate spread | **Not tested** | `results/h5_design_effect.json` |
| `NC-dc` | Duty cycle separates factory work from non-factory work | **Not tested** | `results/nc_duty_cycle.json` |
| `NC-f` | The speed path separates factory work from kitchen work | **Not tested** | `results/nc_frequency.json` |
<!-- coverage-status:end -->

The registered-claim table above is generated; the adjacent limits below are manually maintained coverage limits rather than registered claim-status rows.

| | Status |
|---|---|
| **Does the pipeline agree with a certified ergonomist** | **Not tested, and this is the largest gap in the project.** No expert scored any sample. There is no agreement statistic. Everything above is internal consistency or literature comparison, and neither is validation. |
| **Is the HAL scale mapping correct** | **Verified against the published table within its residual.** Golden tests hold the equations to Radwin 2015 Table 3 cells (`docs/SURVEY.md` S3). What is not verified is whether the ACGIH document has since revised the table; `scale_rev` pins the 2001 edition the fit was made to. |
| **Is the vendor's manipulation label itself accurate** | **Not tested here.** It is measured in `../vernier/docs/COVERAGE.md`, on the same corpus, and that project found the judge's 2-hands figure off by ~6pp against its published value while manipulation reproduced within tolerance. cyclegraph inherits that limitation and does not re-measure it. |
| **Which source frame a 4 Hz instant means** | **Known to one frame, 33 ms.** The box and label at an instant come from a `-vf fps=4` decode whose frame selection is ffmpeg's; the flow pair is located by index from a native-rate decode. The two can differ by one source frame — about 21 px of hand travel at 600 mm/s against a ~96 px box, so the mask can sit partly off the hand. Removing it would need one decode to serve both, which the detector and the speed path do not share. `scripts/build_signal.py` (`stream_pairs`). |
| **Hand speed above ~900 mm/s** | **Under-measured, in the flattering direction, by a factor approaching five.** Past a displacement that depends on the estimator, dense optical flow inside the hand box reports the background's motion — which the rubric then subtracts. *(Corrected 2026-12-04: R5 is withdrawn. This row used to say the flow "smooths across the depth discontinuity"; for Farneback the collapse happens with no discontinuity in the scene and is a search-range limit, `docs/RETRACTIONS.md` R5. The figure is from a synthetic renderer; on public kitchen video the under-report was not shown at the pipeline's frame interval, `docs/DECISIONS.md` D091.)* Measured for Farneback and RAFT-small, at four decode resolutions and five parameter settings; none holds (`docs/DECISIONS.md` D044, D050). The Akkas equation is fitted over **255.3–1288.0 mm/s** (Table 1, as `src/cyclegraph/exposure/hal.py` records it), so most of its upper half is where this bites — a larger portion than D050 first said (D055). Not a bug to fix: it is a bound on what a dense estimator can say. |
| **How far a mask's hand box sits from the detector box the rubric was written against** | **Not measurable, and it scales every speed linearly.** 100DOH's weights are unobtainable (`docs/DECISIONS.md` D037), so the two conventions cannot be run on the same frames and the offset cannot be measured by anyone. A *x*% offset is arithmetically the same as an *x*% change in `hand_breadth_mm`, so `docs/BENCHMARK.md`'s 79.5/90.4 mm rows already report the sensitivity to an offset of about ±6%. Whether the real offset is larger than that is unknown. D047. |
| **Is the pipeline reproducible with the detector it pre-registered** | **No, and this is not a task.** `docs/REPRODUCTION.md` promises a stranger commensurable numbers; the primary detector cannot be downloaded from either link its authors published, and no mirror exists. D037. |
| **Is the corpus representative of factory work** | **Not testable.** No published population definition or site-selection method. |
| **Peak force, and therefore injury risk itself** | **Not measured.** HAL is an exposure axis, not a risk prediction. A high HAL at low force is not the same finding as a high HAL at high force, and cyclegraph cannot tell them apart. |

## What a clean result would and would not license

If every hypothesis holds, the licensed conclusion is narrow: *under one sampling design, on
one corpus, at one revision, hand-activity exposure can be recovered from egocentric video
without new annotation, and its distribution is internally consistent and not implausible
against published values.*

It would not license "this corpus shows workers at risk", "the TLV is exceeded", or "this
measures injury risk." Those are three different claims and cyclegraph tests none of them.
