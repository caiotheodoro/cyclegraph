# What is blocked, by what, and what it costs

Written 2026-09-07, after the pilot closed. `docs/HANDOFF.md` says what to do next; this says
what stops it, in the only three categories that matter: **money**, **a human step**, and
**nothing will ever unblock this**. Conflating them is how a project talks itself into believing
it is one grant away from a result it can never have.

Every cost below is derived from a rate this project measured, and the derivation is shown so a
reader can disagree with it. Where a figure is an estimate rather than a measurement it says so.

## The short version

| | Blocked by | Cost | Who unblocks it |
|---|---|---|---|
| **H1a** — duty cycle across label sources | money, and a design question | ~$5 reduced, ~$9 as specified | you, with a caveat below |
| **Ego4D control** (NC-dc) | **a licence acceptance, not money** | ~$8, est. | **you, in a browser, today** |
| **EPIC control** (NC-f) | **its factory side, which is the gated corpus; the control side is public and was measured post hoc** (D092, D093; `results/access_probe.json`, `results/epic_control_side.json`) | the factory side follows the draw | you, by ruling on the control sample, then the draw |
| **H3, H4, H5** | the main draw, below | — | follows the draw |
| **Main draw, Arm A** | money | **~$450, est. (draft, D089)** | you, once H1a holds |
| **Main draw, Arm B** | money | **~$70, est. (draft, D089)** | a modest top-up |
| **Expert validation** | nothing will unblock it | — | nobody |

## What is *not* blocked, stated first because it is the thing most easily missed

**The Ego4D negative control needs a licence acceptance, not a budget.** `docs/METHOD.md` E7
puts its cost at "small", no sample size is pre-registered for it, and the labeller runs free on
a laptop (`docs/DECISIONS.md` D061's measured 45–67 frames/s on MPS). The detector and flow
stages are the only paid parts, and at the pilot's measured rates a control of the pilot's own
size is **roughly $8** — 4.4 GPU-hours for the detector at the measured 30 frames/s across three
workers, plus about an hour of CPU for the flow. *Estimate, not a measurement: no Ego4D clip has
been decoded.*

`docs/WAVES.md` requires the negative control **before H3**, so this is not optional work that
was deferred — it is the next gate in sequence, and it is the cheapest remaining thing that
answers a pre-registered question. It is blocked on a human accepting Ego4D's terms.

## Blocked on money

### The main draw — the real wall

H1a's outcome selects the arm. **This section is a draft for the owner to sign
(`docs/DECISIONS.md` D089); every figure in it is an estimate and none is a measurement.**

The basis is the published corpus and not the pilot. The corpus is 10,000 hours in 192,903
clips (`AGENTS.md`), so a mean clip is 10,000 × 3,600 ÷ 192,903 ≈ 187 s, which at 4 Hz is ≈ 750
samples. That is the clip `docs/DECISIONS.md` D018 registered Arm B on. The earlier revision of
this section multiplied 40,000 clips by one factory's clip length; that priced more video than
the corpus holds, and it put a figure derived from the pilot in a tracked file. Both are
removed. The per-frame rates are unchanged: they are throughputs of this project's code on
rented hardware, measured on the pilot (`docs/METHOD.md` E3), and they are the only rates
there are.

**Arm A** (H1a holds): 40,000 clips, probe labels. 40,000 × 187 s × 4 Hz ≈ 30M samples.
- Detector: 30M ÷ 30 frames/s ≈ 277 GPU-hours × $1.212 per GPU-hour ≈ **$335**
- Flow/signal: 30M × 0.84 usable ÷ 90 pairs/s ≈ 77 CPU-hours × $1.428 per hour ≈ **$111**
- Labeller: free, at 45–67 frames/s on a laptop (D061) roughly 5 to 8 days of wall-clock
- **≈ $446**
- Ceiling: no draw of 40,000 clips can hold more than the corpus's 10,000 hours, which is
  144M samples. At the same rates that is ≈ $1,616 + ≈ $533 ≈ **$2,150**. The price of the
  real draw sits between the two and is set by which clips are drawn.

**Arm B** (H1a fails): 200 clips, judge-only, ≈ 150,000 frames (`docs/PRE-REGISTRATION.md`).
- Judge: ≈ **$68** at the sibling's paid rate (`docs/METHOD.md` E3, a real invoice)
- Detector: 150,000 ÷ 30 frames/s ≈ 1.4 GPU-hours × $1.212 ≈ $1.7
- Flow/signal: 150,000 × 0.84 ÷ 90 pairs/s ≈ 0.4 CPU-hours × $1.428 ≈ $0.6
- **≈ $70**

**What would change these.** Clip length varies and the allocation rule is not fixed (D088),
so a draw's sample count is not 750 × N. `scripts/draw_sample.py` writes the drawn hours and
the planned sample count into the draw record before anything is decoded; that count, times
the rates above, is the price, and it needs the whole-corpus manifest, which does not exist
yet. Spot pricing, a detector that runs slower off the pilot's hardware, and retries are not
in the figures.

The asymmetry is still the point, and it is smaller than this document used to say: **failing
H1a is about 6× cheaper to act on than passing it** (≈ $446 ÷ ≈ $70), not 35×. That is
not a reason to want it to fail, and the pre-registration fixed both targets before either was
measurable precisely so that this asymmetry could not influence anything.

### H1a itself — and why cheap may be worse than nothing

The judge is a second label source, but the existing probe/judge pair is terminally contaminated for independent-source reading: D038 records that the manipulation head was trained on stored judge responses. `docs/LABEL-SOURCE-ADMISSIBILITY.md` leaves open whether a future cleanly separated pair can satisfy independent-source agreement or whether H1a should instead use teacher-student substitution semantics; this paragraph does not decide that question. The probe's weakness is separate: the sibling project's
rung-1 probe reached a teacher fidelity of **0.6933 against a pre-registered ≥0.90**
(`../vernier/docs/DECISIONS.md` D061, as inherited in `docs/LINEAGE.md`). That figure is the
sibling's probe and not this repository's; an earlier revision of this line attributed it to
"the probe's own fidelity". This repository's manipulation probe has its own held-out figures
in `results/probe_fidelity.json`, which are not H1a's statistic either. H1 exists because a labeller can be stable and wrong — H1b holding
(D069) shows duty cycle is stable across sampling rates and says nothing about whether it is
right.

At the full 4 Hz rate, $5 buys about **two clips**, and a mean absolute difference over two
pairs is not a result. The design that fits is ~30 stratified clips with **both** sources scored
on the *same* subsampled instants, which removes the rate confound entirely.

**The caveat that money does not fix.** H1a assumes the judge is the better source. Weaken it
enough to fit a budget and agreement means "two weak labellers are wrong in similar ways", while
disagreement diagnoses nothing. A cheap H1a can consume the budget and leave H1 exactly as open
as it is now, having also spent the one chance to ask the question cleanly.

`docs/REPRODUCTION.md` permits any OpenAI-compatible endpoint, so a self-hosted VLM on AWS is a
stronger judge for money already allocated. That is the option this document recommends
considering before the API one.

## Blocked on a human step, not money

*Added 2026-12-04 (D096).* The factory corpus was asked again and still refuses an
unauthenticated request (`results/access_probe.json`). What the two control rules can detect
once it opens is in `results/power_controls.json`: the sign test D092 fixed has power below
one half at the 14 videos D093 had unless more than four videos in five truly differ, and
the frequency control's threshold has no fixed error rate because the registration fixes no
precision for the factory side. Neither is amended. A manual reference on public kitchen
frames was measured and gave no reading (`results/visor_manual_reference.json`).

- **Ego4D** — accept the licence. Then it is ~$8 and it is the next pre-registered gate.
- **EPIC-KITCHENS-100** — *corrected 2026-12-03 (D092).* This line said the dataset needs an
  institutional email address, after `../vernier/docs/COVERAGE.md`. It does not: the University
  of Bristol repository serves the videos and the hosted hand detections to an unauthenticated
  request, and `python3 scripts/probe_access.py` writes what each host answered to
  `results/access_probe.json`. The same file records that the factory corpus refuses an
  unauthenticated request for a video shard. So the frequency control is blocked on its
  **factory side** and on one human step: the registration names no EPIC sample, and the owner
  has to rule that the D090 draw (or another) is the control sample. Until both exist
  `scripts/judge_negative_control.py` writes `UNTESTED` with that reason to
  `results/nc_frequency.json`, and `docs/RED-TEAM.md` A4 and A11 stay OPEN. The control side
  measured alone is in `results/epic_control_side.json`; it is post hoc and is not a verdict.

## Blocked permanently — no budget changes these

These are in `docs/COVERAGE.md` and are repeated here so that a reader costing the project does
not mistake them for line items.

- **No ergonomist has scored anything.** There is no agreement statistic against a human expert,
  and everything this project reports is internal consistency or literature comparison. COVERAGE
  calls this the largest gap and it is not a funding problem.
- **Peak force is unobservable from video**, so the TLV is never evaluable and `force_axis` is
  structurally absent from every record.
- **The box-convention offset against the pre-registered detector cannot be measured**, because
  100DOH's weights cannot be obtained by anyone (D037). It is bounded to about ±6% by the
  hand-breadth sensitivity rows and no further (D047).
- **The speed path collapses above ~900 mm/s** against an equation fitted to 1288 mm/s, for both
  estimators, at four decode resolutions and five parameter settings (D044, D050, D059). This is
  a property of dense optical flow with a smoothness prior, not a tuning failure.

## What the pilot already settled, so it is not re-bought

H2a **FAILED**, H2b and H2c **HOLD**, H1b **HOLDS**, H2 **FAILED** as their conjunction. The
corpus aggregate is **SUPPRESSED** by D019's k-anonymity floor — one factory against a floor of
five — which is why H3, H4 and H5 are not answerable here at any price and are listed above under
the draw rather than under money.
