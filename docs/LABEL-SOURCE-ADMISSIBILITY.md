# Label-source admissibility machinery

Synthetic-only evidence-custody machinery for a future H1a label-source comparison. This is
not the H1a measurement, not a replacement for `scripts/compare_label_sources.py`, and not a
repair of the existing probe/judge lineage.

## Scientific boundary

The existing probe/judge pair is terminally contaminated for independent-source reading:
`docs/DECISIONS.md` D038 records that the manipulation head was trained on stored judge
responses. Fresh inference, separate output files, canonical rows, row deduplication, or new
custody statements cannot remove teacher information already embedded in trained parameters.
The machinery here therefore does not judge that pair and does not manufacture a way back
from it.

The owner/scientific question — whether a future cleanly separated pair satisfies
independent-source agreement, or whether H1a should instead be narrowed to teacher-student
substitution semantics — remains open. This document and the code decide neither branch.

The strongest positive verdict is exactly `SEPARATION_POLICY_SATISFIED`. It means only:

> policy conformance over declared and hash-bound lineage

It never means statistical, semantic, causal, physical, or epistemic independence. It has no
effect on H1a, Arm A, Arm B, the measurement card, or any exposure claim.

## Object family

The `lsa/v0-synthetic` object family is deliberately separate from the comparator output-object
algebra frozen in `docs/DECISIONS.md` D129. It reuses general engineering principles —
closed schemas, fail-closed absence, exact bytes, hostile fixtures — but not comparator outcome
rows, comparator arm trust, adapter trust, or masked-output semantics.

The evidence bundle contains these objects, separately produced and separately sealed for the
reference and candidate roles:

- `AdmissibilityPolicy`
- `FrozenSamplePlan`
- `SourceRoleDeclaration`
- `FrozenInputManifest`
- `DependencyLedger`
- `CustodyAttestation`
- `ProductionRunManifest`
- `LabelBatchManifest`
- canonical JSONL label rows

The only output is a `PairwiseAdmissibilityVerdict`. It carries label-row, batch-manifest,
dependency-ledger and custody-object hashes, counts, digests of free-form source-instance
and policy identifiers, role identities, attestation classes, closed machine-readable reason
codes beside human review details, `proof_class` fixed to
`policy_conformance_not_independence`, `scientific_effect: none`,
`arm_selection_effect: none`, and `owner_decision_required: true`. Raw free-form evidence
identifiers are not copied into the verdict, because provenance strings must not become a
channel for scientific claim prose. It does not carry label
rows, per-sample values, agreement statistics, H1a verdict words, or arm-selection outcomes.

## Canonical byte and schema profile

`src/cyclegraph/lsa.py` implements strict UTF-8 JSON evidence parsing. The profile rejects
byte-order marks, CR/CRLF line endings, non-finite tokens, unknown fields, missing fields,
wrong types, wrong object-member order, wrong row order, duplicate rows, duplicate object
members, and duplicate object identities. Duplicate object members are rejected recursively
even when both values are identical: ambiguous evidence bytes are a custody defect before any
semantic question arises. Hostile nesting or integer growth that exceeds the strict parser or
serializer limits is a schema failure, never an evaluator crash.

Rows are canonical JSONL. Strict integers reject Booleans, numeric strings, and integer-valued
floats. Times in the synthetic fixture are fixed decimal strings so lineage admission does not
depend on host floating-point formatting. The complete row sequence must match the frozen
sample plan exactly; equal counts are insufficient because permutation, duplication plus
omission, or substitution can hide behind a count.

## Dependency and custody rules

Source-role model, prompt, and training identities are either explicit absence markers or
`sha256:`-prefixed digests. A digest is admitted only when that exact digest is bound into the
frozen input manifest or dependency closure; a model name, repository path, version string, or
unbound digest is not evidence identity.

A dependency ledger is a directed graph. Edges name the parent artifact, child artifact,
hashes, edge type, stage, and custody lane. The validator constructs the transitive ancestry
of each role's sealed rows. It rejects dependency cycles, endpoints outside the closure,
repeated edges, artifacts that do not reach the production output, frozen inputs that do not
reach the output, lane mismatches, and shared/external inputs that are absent from or different
from the frozen input manifest. Every terminal-ancestry artifact with no declared parent is a
production source and must itself be present in the frozen input manifest with the same hash;
a ledger-only raw input therefore cannot bypass freezing merely by naming itself role-produced.
Cycle detection and ancestry traversal are iterative, as are
the identifier and verdict-overclaim tree scans. A schema-conformant dependency chain deeper
than Python's recursion ceiling therefore remains ordinary evidence to validate: a valid chain
can satisfy the separation policy, while a cyclic or contaminated chain returns a fail-closed
verdict. Neither case may terminate as an uncaught evaluator recursion error.

Contamination is transitive. A reference output or output-derived artifact that reaches the
candidate's training data, model weights, prompt lineage, calibration, threshold, frame
selection, architecture or hyperparameter selection, abstention rule, cache, workspace, or
production output is terminal for that candidate lineage. Reverse contamination is equally
terminal. Agreement feedback before sealing is forbidden. Renaming, transforming, distilling,
or compressing teacher responses does not erase ancestry; weights-only lineage is therefore
rejected when its training closure cites teacher outputs. The forbidden-edge list is governed
rather than bundle-selected: omitting or reordering part of it makes the policy invalid, so a
weaker policy cannot be laundered into the same positive status.

Custody is evidence, not proof. The roles must have distinct lane, custodian, and source-instance
identities. Production and dependency edges must use the declared lane. Custody attestations
must cover the declared frozen inputs in the read set and the sealed rows in the write set,
must not include the other role's rows in the read set, and must disclose self-attestation
rather than inflating it. A positive verdict exposes attestation classes. Even distinct keys
or lanes cannot prove the absence of memory, conversation, copied prompts, undeclared files,
or shared pretraining.

## Fixtures and use

The committed positive fixture is `tests/fixtures/lsa/valid_separation/`. It is deterministic,
synthetic, small, and regenerated byte-for-byte by
`scripts/build_lsa_synthetic_fixtures.py`. `tests/test_lsa_admissibility.py` demonstrates valid
separation and fail-closed rejection for direct, transitive, threshold-selected, reverse, and
weights-only teacher-student lineage; same-lane, same-custodian, cross-read, shared-cache,
agreement-feedback, and post-seal-mutation custody failures; duplicate keys; schema coercion;
non-finite and byte-profile violations; member/row ordering defects; coverage defects;
dependency cycles; object-identity collisions; mutable frozen inputs; and attempted
independence/H1a/arm/owner overclaiming.

Evidence paths are confined to the bundle directory. Absolute paths, parent traversal, and
symbolic or aliased evidence files are refused rather than followed.

The read-only evaluation entrypoint is:

```sh
python3 scripts/admit_label_sources.py BUNDLE_DIR --out VERDICT.json --created-utc TIMESTAMP
```

The output path is write-once. The timestamp must be explicit so a fixed evidence bundle and
fixed timestamp regenerate the same verdict. Evaluation never writes or edits the input bundle.

## Residual limits

These limits are part of the machinery, not caveats optional in downstream prose:

1. An undeclared copied input cannot be detected by a ledger of declared inputs.
2. Paraphrased or manually transcribed teacher judgments may evade byte identity.
3. Two genuinely separate production lanes can still share pretraining, ontology, or
   inductive bias and therefore have correlated errors.
4. Separation says nothing about construct validity, correctness, informativeness, or the
   null-labeller weakness of an agreement statistic.
5. Self-attested custody remains self-attested even when structurally valid.
6. The owner's independent-source-versus-substitution-semantics decision remains required.
7. A positive verdict is inadmissible as evidence that H1a holds, that either arm is selected,
   or that any real-world measurement exists.
