# Pre-corpus design correction package (owner amendment text)

**Status:** drafted before any validation output in this round and before any corpus exposure
value exists. This file is the exact owner-facing amendment package required by the round-25
critique. It is not itself a merged decision and does not silently amend
`docs/PRE-REGISTRATION.md`. Every implemented estimator introduced beside it is therefore
named as a **limited post hoc estimator**, never as registered H3, H4 or H5.

No corpus frame, exposure value, paid label, private annotation, secret, or identifiable-unit
result is used by this package. Public synthetic simulations are the only validation evidence
it permits before the owner freeze. `docs/DECISIONS.md` D099 records the implementation
decision; it deliberately does not widen registered H3, H4 or H5.

## Exact decision text proposed for `docs/DECISIONS.md`

> ## D099 — Pre-corpus probability-design correction: H4M/H5M are explicitly post hoc model-based estimators, missing HAL changes the estimand unless bounded or weighted, and no independent-label validation is claimed while blinded labels are unavailable
>
> 2026-12-07. **Owner amendment proposed before access, before any registered draw and before
> any corpus exposure value.** No corpus frame, clip, worker-level value or exposure value was
> read. The probability allocation uses duration, worker membership, factory membership and
> frame counts only. The statistical validation is synthetic.
>
> **Estimands.** Existing H3, H4 and H5 remain measured-draw estimands exactly as v1.7.0
> states. They are not widened by implementation. If this amendment is adopted, two new
> quantities are introduced under separate names: **H4M**, the model-based ratio
> `sigma_F^2 / sigma_W^2` in the Gaussian nested random-effects representation
> `y_ic = mu + u_f + v_i + e_ic`, and **H5M**, the allocation-aware design-effect score of the
> weighted clip mean induced by that covariance model. H5M is a dependence test using the untruncated
> method-of-moments covariance contrast, so the statistic can fall below one under independence
> or negative dependence. Components truncated at zero may be reported descriptively, but the
> inferential design-effect score is not truncated into a tautology; finite-population
> cancellation remains outside the model unless a future design-based estimator carries it. H4M and H5M are conditional model-based quantities, not
> finite-release design-based estimands, not random variables identified by marginal inclusion
> probabilities, and not replacements for registered H4/H5 unless a later pre-exposure
> amendment explicitly says so.
>
> **Allocation.** Arm A's lawful target is the finite set of eligible clips defined before
> decode. Every eligible worker with at least one eligible clip receives positive allocation
> when the registered size permits it; every eligible clip in that worker then has nonzero,
> computable inclusion probability `n_i/N_i`. The allocation uses a capped iterative
> largest-remainder rule with seeded tie order fixed before outcomes. The exact frame hash,
> allocation hash, seed, canonical serialization, algorithm version and aggregate allocation
> quantiles are recorded. No per-worker allocation leaves private processing. If positive
> inclusion for every eligible worker cannot fit in the registered size, the design is
> `INFEASIBLE`; it is not repaired by silently dropping workers. Arm B remains a measured-draw
> estimand only because 200 clips cannot give all frame workers positive inclusion
> probability; H4 and H5 stay `UNTESTED_ARM_B` under it.
>
> **Uncertainty.** H4M/H5M uncertainty is explicitly model-based and conditional on the fixed
> allocation. The implementation must state the Gaussian nested-effects assumption, the
> boundary rules, singular/nonconvergence outcomes and zero-denominator outcomes. It must not
> call inverse-probability weighting alone design-based uncertainty. If a finite-population
> design-based estimator is later wanted, it must carry second-order inclusion probabilities
> or a repeated-draw replicate design through the actual allocation and measurement pipeline;
> marginal inclusion probabilities alone are insufficient.
>
> **Missingness.** A sampled clip with no valid HAL is measurement nonresponse. Dropping it is
> not release-wide inference. The primary model-based variance estimators are restricted to
> the explicitly renamed responder population unless a frozen missingness model supplies
> inverse-response weights, or bounded/sensitivity analysis is reported. Missing clips are
> counted by mechanism in internal records and by aggregate suppression-safe counts in public
> artifacts. Any outcome-dependent missingness mechanism makes the release-wide interpretation
> infeasible rather than complete-case.
>
> **Validation dependence and operating characteristics.** Exact independent sign-test power
> is not claimed for clustered validation samples. Validation power must be joint over the
> whole decision rule and must reproduce the hierarchical sampling units: factories, workers,
> clips and measurement nonresponse. Marginal component powers may be reported only as
> labelled component powers and never as validation power.
>
> **H1a and construct validation.** The human-reference accuracy endpoint is not registered
> H1a interchangeability; if adopted it is a separate accuracy validation. No independent H1a
> labels and no two blinded qualified ergonomist raters are available under the repository's
> current constraints. The correct artifacts are therefore `INFEASIBLE`, with no fabricated
> labels, no public kitchen-label substitute and no weakened positive-looking validation. The
> human-review workflow must fix temporal alignment, rater reliability, adjudication,
> confidentiality, access logging, retention, deletion and incident handling before any rater
> sees a clip.
>
> **Reverses if:** before any corpus exposure value is read, the owner replaces this package
> with a fully specified finite-population design-based estimator carrying the missing
> inclusion probabilities or replicate design; or lawful blinded human labels and qualified
> ergonomist review become available under the frozen workflow, in which case the infeasible
> validation artifacts are replaced by a fresh pre-specified validation rather than edited in
> place. The post hoc H4M/H5M names may be retired only by a dated entry that says whether
> registered H4/H5 are being widened or preserved.

## Exact replacement sentences proposed for `docs/PRE-REGISTRATION.md`

These are owner-ready text only. They are not applied here because applying them requires the
decision entry, amendment block and hash chain in one governed change.

1. After the measured-draw narrowing: “Separate post hoc model-based variance-component
   quantities may be reported under the names H4M and H5M. They are conditional on a stated
   nested random-effects model and the fixed allocation, are not finite-release design-based
   estimands, and do not replace H4 or H5.”
2. In the Arm A draw paragraph: “If a probability draw is adopted before exposure, every
   eligible worker and every eligible clip in the target frame must have nonzero, computable
   inclusion probability; a design that cannot provide that within the registered size is
   infeasible rather than silently narrowed.”
3. In the missing-data rule: “A sampled clip without valid HAL is measurement nonresponse.
   Complete-case estimation is inference to the responder subset and is never described as
   release-wide unless missingness is addressed by a frozen weighting, bounding or sensitivity
   procedure.”
4. In the uncertainty paragraph: “Bootstrap or parametric intervals for model-based H4M/H5M
   are model-conditional uncertainty statements. They are not finite-population confidence
   intervals unless the repeated allocation and sample-selection mechanism is carried through
   the variance calculation.”

## Frozen implementation consequences

- H1a independent-reference validation and construct validation are blocked artifact machines
  only under current resources. Their terminal states are `INFEASIBLE`; `NONINFORMATIVE` is
  reserved for a validation that actually ran and cannot distinguish the comparator.
- H4M/H5M are joint outputs of one fitted covariance model. Power, false support and coverage
  are joint operating characteristics of the full decision rule, not isolated margins.
- Validation artifacts carry canonical JSON hashes, implementation hashes, dependency versions,
  platform, random-generator specification, seed, corpus-independent input declaration and
  aggregate-only provenance. Bare hashes of low-entropy private evidence are forbidden.
- Public artifacts never carry identifiers, per-worker allocations, pilot values or numeric
  expert/pilot statistics. `results/` is scanned by the existing gates.
