# VISOR corrected-protocol disposition: proposed owner-decision text

Post hoc machinery decision support for `docs/DECISIONS.md` D138. This document does not
record an owner decision, does not rerun VISOR, and does not alter
`results/visor_manual_reference.json`. The only quantitative evidence surface is the
synthetic artifact `results/visor_alignment_power.json`; every scenario, fixture and table in
it is labelled synthetic.

## Evidence boundary

`results/visor_alignment_power.json` estimates the resolution of the corrected alignment gate
under explicitly synthetic square-box, motion, jitter, noise and contact-persistence models.
It uses no VISOR record as an input. It is not evidence that the corrected gate passed, would
pass, or should be applied to the already-opened VISOR records. In particular, independent
detector jitter can itself create temporal contrast, so the simulator must not be read as a
pure hand-motion resolution proof. NC-f, NC-dc and H1a remain `UNTESTED`.

## Proposed owner-decision text

The following text is proposed for the owner to adopt, reject, or amend. It deliberately
ends without a choice.

> The VISOR manual-reference artifact written under D094 and reported in D096 is terminal
> evidence in its present form. Its alignment check did not pass, all readings remain
> withheld, and the artifact's bytes are not to be rewritten. The corrected graded alignment
> gate described after D096 is new decision machinery whose resolution has been examined only
> synthetically in `results/visor_alignment_power.json`.
>
> I choose exactly one of the following dispositions:
>
> **A. Machinery repair.** The corrected graded alignment gate is a repair of defective
> measurement machinery in the protocol already fixed by D094, not a new measurement. I accept
> responsibility for the inferential consequence that the repair was formulated after the
> terminal alignment outcome and post hoc diagnostic were seen. One governed recomputation
> path may therefore be authorized under the repaired rule, using only custody-preserved
> records already opened under D094/D096. The terminal artifact remains unchanged as the
> historical record. Any new output must state this machinery-repair ruling, must not overwrite
> the terminal artifact, and must present the repaired readings as conditional on this ruling.
> If the owner does not explicitly authorize use of the already-opened records, this branch
> authorizes nothing.
>
> **B. New measurement.** Use of the corrected graded alignment gate on the already-opened
> VISOR records would be a new measurement rather than machinery repair, because the
> low-resolution original gate and the data-shaped diagnostic were both seen before the
> corrected rule was formulated. The terminal artifact therefore remains terminal forever:
> its withheld words are never rehabilitated, and D093's clause remains neither fired nor
> discharged by that artifact. The corrected gate may be fixed prospectively only for
> non-overlapping manual-reference data not yet opened, under a new protocol committed before
> those data are accessed. If no such data exist, the manual-reference question stays open
> rather than being answered by the terminal artifact.
>
> Under either branch, synthetic power machinery is not scientific evidence about VISOR,
> factories, hand speed, HAL or exposure. Under either branch, a future unresolved corrected
> gate is fail-closed evidence of inadequate resolution, not proof of either alignment or
> misalignment. The choice is unmade in this document and must be recorded by the owner in a
> later dated decision before any corrected-protocol measurement or recomputation begins.

## Consequences that are not optional

- `results/visor_manual_reference.json` is never mutated in place.
- `results/visor_alignment_power.json` is not an outcome row, comparator outcome, corpus
  measurement or claim-status change.
- The simulator's sensitivity tables constrain what the corrected machinery can resolve only
  inside their stated synthetic contract. They do not make either owner branch more correct as
  a matter of scientific governance.
- If the owner chooses machinery repair, the implementation lane still needs independent
  verification of custody and exact inputs before any recomputation evidence is admitted.
- If the owner chooses new measurement, the implementation lane still needs a protocol fixed
  before access to non-overlapping data; otherwise the same selection defect repeats.
