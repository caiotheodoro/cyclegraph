# Evals card

What is evaluated, how, and what the evaluation cannot tell you. The structure is fixed at
W0 so results land in a decided shape; v1.1.0 added rows, none was removed.

## The evaluations

| Eval | What it measures | Ground truth | Runs at |
|---|---|---|---|
| H1a | Duty cycle across label sources | None — agreement between two unvalidated sources | W4 |
| H1b | Duty cycle across sampling rates | None — self-consistency | W4 |
| H2a | Spectral bout frequency vs. transition counting | None — two estimators on one signal | W5 |
| H2b | Spectral resolvable fraction | Definitional | W5 |
| H2c | Hand-box coverage and flow-null rate on the speed path | Definitional | W5 |
| NC-dc | Factory vs. Ego4D, duty-cycle gap and HAL gap | None — a contrast | W6 |
| NC-f | Factory vs. EPIC-KITCHENS-100, speed-path HAL gap | None — a contrast; the A4/A11 test | W6 |
| H3 | Median HAL inside [2.4, 6.2] | External, a cohort mean ± SD rather than a label | W7 |
| H4 | Variance decomposition | Definitional; `UNTESTED` under Arm B | W7 |
| H5 | Design effect ≥ 1.2 | Definitional; `UNTESTED` under Arm B | W7 |
| A14 | Rotation-only and translation-only synthetics, static hand | Synthetic, exact | W3 |

## Read the ground-truth column

**Eight of eleven evaluations have no ground truth.** They are consistency checks or
contrasts. An instrument can be perfectly self-consistent and perfectly wrong, and every one
of these would pass in that case.

The ones that reach outside are H3, which compares against a cohort distribution and is
plausibility rather than agreement; the two negative controls, which establish contrasts
rather than labels; and A14, which has an exact answer because it is synthetic.

This is the honest shape of an evaluation suite built without an expert anchor
(`docs/DECISIONS.md` D009), and it is stated here rather than inferred from the table.

## What would change it

One evaluation, not currently possible: a certified ergonomist scores a stratified sample of
whole clips on HAL, blind to the pipeline's output, on a sample drawn before any score is
seen. `docs/RUBRIC.md` fixes that protocol in advance precisely so the result would be
reportable whatever it said.

The best published third-person system reports a cross-domain RMSE of 0.74 HAL points
against observers (`docs/SURVEY.md` S2; abstract-sourced, `[S]`). That is the honest prior for how far this port
could be off, and nothing here measures it.

## Post hoc instrument checks, outside the table

Two measurements added on 2026-12-02 are not evaluations of an exposure estimate and are
kept out of the table for that reason. `results/flow_gain_controls.json` is a one-plane and
texture-family control of the synthetic gain sweep; it led to `docs/RETRACTIONS.md` R5.
`results/epic_instrument.json` reads hand displacement in pixels and Farneback's behaviour on
eight public EPIC-KITCHENS-100 videos, against an automatic hand detector and not a manual
track. It is not the registered frequency control, which stays `UNTESTED`, and it computes
no HAL. `docs/DECISIONS.md` D090 fixed the protocol and D091 gives the results, including
that the under-report is not shown at the pipeline's own frame interval.

## Pre-corpus design-correction validation

`results/allocation_audit_synthetic.json`, `results/estimator_validation.json`,
`results/h1a_independent_validation.json` and `results/construct_validation.json` are a
separate pre-corpus gate, not rows in the evaluation table and not corpus evidence. They test
whether the proposed probability allocation and the explicitly post hoc H4M/H5M estimators
behave as programs on synthetic frames with known truth.

Their claims are bounded in both directions:

- the allocation audit says inclusion probabilities are computable and positive on the
  synthetic metadata frame only;
- the estimator artifact reports joint H4M/H5M operating characteristics under the stated
  bounded Gaussian hierarchical simulation, and a run below 20,000 replicates is labelled
  bounded rather than acceptance;
- independent H1a reference validation and construct validation are `INFEASIBLE` under
  current resources, with no fabricated labels and no kitchen-label substitute;
- registered H3/H4/H5 remain measured-draw and untested in `MEASUREMENT_CARD.json`.

The committed bounded run is 50 outer replicates per scenario with 50 parametric bootstrap
replicates inside each (`results/estimator_validation.json`). On the clean shape scenarios,
point H4M support at true ratio 2.0 is 0.72 to 0.88 and point H5M support at true design
effect 1.5 is only 0.16 to 0.26. Point false support is 0.00 to 0.06 for H4M at ratio 1.0 and
0.00 for H5M at design effect 1.0. Those are Monte-Carlo point rates, not acceptance verdicts:
the same artifact carries Clopper-Pearson Monte Carlo intervals, no registered floor is met
after that uncertainty is carried, and the main-draw state is `INDETERMINATE_BY_DESIGN`. This
is a negative feasibility result about the estimator/design package at the bounded simulation
size, not evidence about the corpus.

## Golden-case requirement

Every statistical unit ships at least one test with a hand-computable expected answer:

- the two HAL equations against Radwin 2015 Table 3 cells, within the paper's residual;
- the bootstrap against synthetic clustered data with a known design effect, within 12%
  (the relative standard error of a 400-cluster variance estimate is ~7%, so 10% would be
  a coin flip on a fixed seed and 12% is the honest bound);
- the duty-cycle estimator against a series whose mean is known by construction;
- the spectral estimator against a synthetic signal of known frequency;
- the speed estimator against a rotation-only synthetic with a static hand (zero residual)
  and a translation-only synthetic whose residual is published as the path's floor.

`pytest` passing is not sufficient acceptance for these units on its own. `docs/WAVES.md`
carries the review rubric.
