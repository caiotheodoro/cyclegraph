# Dataset card

The narrative for what cyclegraph would publish. `hf/dataset/README.md` is the generated
release artifact that interpolates live numbers into this text; it is derived and
gitignored, and every number in it must trace to a file under `results/`.

**Nothing is published yet.** W0 is documentation only.

**Not to be confused with the W9 release.** `hf/dataset/` and the Hugging Face dataset
`caiotheodoro/cyclegraph-flow-gain` are built by `scripts/export_hf_dataset.py` from
`docs/BENCHMARK_CARD.md`, and they carry the synthetic flow-gain benchmark, not the exposure
records described below. None of the four configs this document proposes exists. When the
corpus stages unblock and these records are real, the two releases stay separate
(`docs/DECISIONS.md` D071, D072).

## What would be released

Derived exposure records — never frames, never clips, never media of any kind.

| Config | Contents |
|---|---|
| `clip_estimates` | One row per clip: duty cycle, spectral bout frequency, RMS hand speed, HAL on both paths, exclusion status. **No grouping key of any kind** — no worker, factory, or opaque surrogate |
| `bootstrap_replicates` | Row-indexed B = 10,000 replicate-mean vectors: the exact cluster-bootstrap means behind every published registered interval, the exact factory-bootstrap means behind every published sensitivity interval, and the exact iid means where that contrast applies. A suppressed or unevaluable row, and the degenerate worker-collapsed iid contrast, are explicit nulls rather than omissions |
| `aggregates` | `ExposureAggregate` rows: corpus, and size-tercile strata above the D019 floor; a second tercile is withheld when complementary suppression is needed to stop differencing. Every row carries `estimand: "measured_draw"` |
| `results` | The raw result JSONs each claim in the card cites |

Plus copies of `CONTRACTS.md`, `docs/PRE-REGISTRATION.md` and `docs/RUBRIC.md`, so the
release is self-describing.

## What would never be released

- Any frame or clip. The corpus is Build AI's to distribute and the workers' likeness is not
  Build AI's to license — the same argument `../vernier/docs/ETHICS.md` makes about
  republication, and it applies with more force here because these records are about bodies.
- Any real or surrogate `worker_id` or `factory_id`. An earlier draft proposed a salted
  opaque key; it was dropped because a stable grouping key, salted or not, lets anyone
  compute per-group means from `clip_estimates`. The rows ship with no key, and the
  registered and sensitivity intervals are reproducible from `bootstrap_replicates` instead.
  These are within-draw resampling-instability ranges for the measured-draw estimand,
  not confidence or credible intervals for unmeasured release units or for the fixed
  measured-draw mean (`docs/DECISIONS.md` D098).
- Any per-worker, per-factory or sub-floor statistic, in any form.

## Provenance

Derived from `builddotai/Egocentric-10K`, raw release, at a pinned revision recorded in
`corpus_rev` on every record. Apache-2.0 upstream. `docs/ETHICS.md` states what the upstream
licence does and does not settle.

## Known limitations

Every entry in `docs/COVERAGE.md`, and above all: no expert agreement statistic, and no force
axis. A user of these records is measuring one axis of a two-axis criterion, computed by an
unvalidated instrument.
