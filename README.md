<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/mark-dark.svg">
    <img src="docs/assets/mark-light.svg" alt="" width="100" height="72" align="absmiddle">
  </picture>
  &nbsp;cyclegraph
</h1>

<p align="center"><strong>A dataset vendor's quality metric, read as an occupational-exposure metric.</strong><br>
6 claims have been withdrawn, the shipped result is synthetic, and no registered claim has been tested on the corpus.</p>

<p align="center">
  <a href="https://github.com/caiotheodoro/cyclegraph/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/caiotheodoro/cyclegraph/ci.yml?branch=main&amp;style=flat-square&amp;label=validate&amp;labelColor=111111" alt="validate workflow status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-666660?style=flat-square&amp;labelColor=111111" alt="License: Apache-2.0"></a>
  <a href="https://doi.org/10.5281/zenodo.24481779"><img src="https://img.shields.io/badge/doi-10.5281%2Fzenodo.24481779-666660?style=flat-square&amp;labelColor=111111" alt="DOI: 10.5281/zenodo.24481779"></a>
</p>

<p align="center"><a href="#status"><strong>Status</strong></a> · <a href="#what-this-cannot-do-said-first">What this cannot do</a> · <a href="docs/RETRACTIONS.md">Retractions</a> · <a href="#reproduce">Reproduce</a> · <a href="#map">Map</a> · <a href="#data-and-license">Data and license</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
    <img src="docs/assets/hero-light.svg" alt="Illustration, not a measurement. Left, captioned 'a hand on video', a dashed light trail loops once, then runs on to the right along a thin line that holds the same six dashes straightened, captioned 'frames labelled active manipulation'. Above them, captioned 'duty cycle', the same six are pushed together in lime on a line with the same two ends and fill part of it." width="880">
  </picture>
</p>

**A dataset vendor's quality metric is, dimensionally, an occupational-exposure metric.
This project reads it that way; the corpus measurement itself is blocked on cost.** What has
shipped is the instrument check, and it found that dense optical flow inside a
hand box stops reporting the hand well before anyone would notice — the
[flow-gain result](writing/flow-is-not-hand-speed.md), reproducible with no corpus, no token
and no GPU. The short paper, [`paper/cyclegraph.tex`](paper/cyclegraph.tex), reports it with a
seed spread; the essay's single-seed claims were corrected there
([`docs/RETRACTIONS.md`](docs/RETRACTIONS.md) R1 to R3).

**6 claims have been withdrawn, and the result is synthetic.** Besides R1 to R3: the advice
to use sparse tracking instead rested on nothing, and a sparse tracker run since ends on the
same shelf (R4); the statement that the depth boundary causes the collapse is wrong for
Farneback, which collapses with no boundary in the scene (R5); and the claim that the crossing
is unchanged under a static camera is refuted by the matched control, under which every
estimator crosses earlier (R6). The paper source in this tree withdraws R4 and R5 in its text
and appendix and already states the static-camera refutation now formalized as R6; the deposited
PDF (v2.0) still carries the statements withdrawn as R4 and R5. On public
kitchen video the under-report was seen only where frames were skipped and **not at the
interval the pipeline uses** (`results/epic_instrument.json`, D091), and the control side of
the frequency control reads low and does not separate repetitive from other kitchen activity
(`results/epic_control_side.json`, D093). Against hand masks and contact labels that people
drew on public kitchen frames, the alignment check fixed beforehand did not pass, so the
numbers are published and **no reading is given a word** (`results/visor_manual_reference.json`,
D096). The control rules' power is in `results/power_controls.json`. No registered claim has
been tested on the corpus.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/fig-flow-gain-dark.svg">
    <img src="docs/assets/fig-flow-gain-light.svg" alt="Line chart of flow gain against hand displacement between frames for Farneback and RAFT-small on synthetic renders. Both start at the hand's true speed and fall to a shelf near the depth ratio." width="880">
  </picture>
</p>

Flow gain inside the hand box on rendered synthetics, mean and seed range by hand displacement (`results/flow_gain_seeds.json`). No corpus frame is behind it. Regenerate: `python3 scripts/make_readme_figure.py`.

Build AI sells 10,000 hours of egocentric factory video and publishes one quality figure: the
share of 10,000 randomly sampled frames that a language model (`gemini-2.5-flash`) labelled *active
manipulation* — the wearer visibly using their hands to work on or handle objects. It is an
aggregate over a frame sample, not a flag the corpus carries per frame, and the vendor's card
gives no interval and no human label. The number is sold as data quality. Buyers read it as data quality. The
computer-vision literature reads it as data quality.

The hypothesis behind this project is that active-manipulation labelling could serve as a
proxy for **duty cycle** — not that the vendor's published aggregate already is one. In the
TLV, duty cycle is the fraction of a cycle spent in exertion; the vendor label is about visibly
working on a workpiece. Exertion has a force component that visible manipulation does not,
and idle grip is manipulation-shaped but not exertion, so the equivalence is unvalidated and
the attack stays open and fatal
(`docs/RED-TEAM.md` A3). Duty cycle is a primary input to the **ACGIH TLV for Hand Activity
Level**, the occupational-health standard for repetitive hand work — the standard whose whole
purpose is predicting musculoskeletal injury on exactly this kind of job.

That proxy reading remains unvalidated here, and the two communities do not share a corpus.

## Who uses this answer, and what a wrong one costs

**The users are** an occupational-health or EHS lead ranking recorded jobs for ergonomic
review, a researcher or dataset buyer deciding whether the vendor's active-manipulation
figure can serve as a duty-cycle input, and the vendor whose figure is read that way. Workers
on fast jobs lose in the under-read direction: dense flow under-reports hand speed, so HAL is
under-read and the job ranks too low. The opposite error costs review effort on jobs that
need none; no committed figure prices a review, so that direction is named and not priced.

At 602 mm/s the synthetic instrument check under-reads HAL by 0.7 on average
(`results/stakes.json`). Read through the opened cohort's HAL-only association, that is about
2.1 extra carpal tunnel cases per 1,000 worker-years; on the same basis, that is about
57.5 days away from work for the cases that lose time. The days figure uses a median over cases
with days away, not a mean over every case. Both hazard ratios' 95% intervals include 1 (Kapellusch et al. 2014),
so the interval on this cost includes zero: the cohort cannot rule out that an under-read of
this size causes no extra cases.

The cohort sampling interval and the renderer seed range are reported side by side in
`results/stakes.json`; they are different kinds of spread and are not combined. The fastest
row is flagged as extrapolation there, because its mean under-read is several HAL units, and
δ comes from rendered synthetics, not from a measured job or corpus distribution. Force
remains absent, so no action-limit or TLV category is priced; the force-adjusted hazard ratio
is reported beside the HAL-only primary ratio as a sensitivity calculation, not as evidence
that force was observed.

## Why this viewpoint is empty, and it is not because nobody thought of it

Automated ergonomic assessment from video is a mature field with commercial patents behind
it, and HAL specifically has been recovered from video by one lab since 2013. Every system
that could be opened is **third-person**. That is not an accident of fashion: RULA and REBA
— the whole-body indices — score trunk, neck and legs, and a head-mounted camera never sees
a trunk. Egocentric ergonomics is empty because the standard instruments are ill-posed from
that viewpoint.

The hand-and-wrist standards are not. HAL, the Strain Index and OCRA were built for
repetitive manufacturing work and score what an egocentric camera does see. `docs/SURVEY.md`
ran the novelty gate on this claim on 2026-09-05 and it cleared, narrowly: the instrument is
not new, the reading of the vendor's number is.

## What this cannot do, said first

**There is no certified ergonomist in this project.** No expert scored a sample, so there is
no agreement statistic, and cyclegraph cannot claim it measures Hand Activity Level
*accurately*. That gap is the largest thing wrong with this work and it is not closed by
anything below.

**Peak force is not observable from video.** The full TLV needs it. cyclegraph computes the
HAL axis and reports the force axis as absent, never estimated. `docs/COVERAGE.md`
enumerates every TLV input and marks each one.

So the honest description is: an argument, an instrument, a protocol for a distribution at
unprecedented scale, and a set of internally verifiable results — not a measured distribution
or a validated occupational-health finding. `MEASUREMENT_CARD.json` carries
`verdict: NOT_VERIFIED` until that changes.

## What it does claim

| | |
|---|---|
| **The argument** | A published per-frame quality statistic is dimensionally an exposure primitive. Checkable by inspection, not by experiment. |
| **The instrument** | Borrowed, not built: the Radwin lab's published speed–duty-cycle and frequency–duty-cycle HAL equations, fed from egocentric video with no new annotation. Hand speed from optical flow inside detected hand boxes, ego-motion subtracted; spectral bout frequency as a cross-check and a stated lower bound. |
| **The distribution** | *Not produced.* The aim is HAL across 85 factories and 2,144 workers (2,153 published; `../vernier/docs/UPSTREAM-FINDINGS.md` F12), reported at corpus level and, where a k-anonymity floor is cleared, by factory-size tercile. Nothing finer. Under v1.7.0 the rows would be measured-draw estimands, not design-based estimates of unmeasured clips or workers (`docs/DECISIONS.md` D098). |
| **The verifiable results** | *Mostly not produced: the card records 3 claims holding on the pilot, 2 failed and 7 untested.* The plan is two label sources against each other; two sampling rates; spectral frequency against transition-counting; hand-box coverage and flow-failure rates; two negative controls on two corpora; variance decomposition; the design effect on clustered estimates. None needs external ground truth, and the evals card says so. Post hoc (`docs/DECISIONS.md` D093): the control side of the frequency control was measured alone on public kitchen video and two of its four readings went against the instrument (`results/epic_control_side.json`); neither control has a verdict, because the factory side is not accessible (`results/access_probe.json`). |

## What is measured is people, and that decides the reporting

The corpus is recordings of identifiable workers whose consent instrument is not published.
Consent for AI-training data collection is not consent for occupational-health assessment.

**Nothing is reported at a unit any person or site could be identified by.** Worker and
factory identifiers are variance units — they are load-bearing for every interval, because
clips from one worker are not independent observations — and they never appear in a result.
The same pipeline that flags injury risk also yields worker-productivity surveillance; the
aggregation floor is what separates them, and it is enforced at a module seam rather than by
intention. `docs/ETHICS.md` states the basis, and states why suppressing the work would not
be neutral either.

## Status

<!-- status:start -->
The verdicts below are regenerated from `MEASUREMENT_CARD.json`; the card, not this
table, is the machine-readable record. `Not tested` means no registered evidence has been
taken yet. Pilot verdicts are not corpus measurements. The evidence column is the
artifact named by the card; for an untested claim that is the registered output path,
not a claim that the file exists. Private pilot artifacts stay absent from the tracked tree.

| Claim | In plain words | State | Evidence | Decisions |
|---|---|---|---|---|
| `H1` | Duty cycle belongs to the clip, not to the labelling tool | **Not tested** | `results/pilot/h1.json` | D010, D018, D020, D038, D062, D069, D075 |
| `H1a` | Independent label sources give the same duty cycle on the same clips | **Not tested** | `results/pilot/h1a.json` | D010, D018, D020, D038, D040, D062, D069, D075, D088, D089, D092, D093, D094, D096, D135, D138, D139, D142, D145, D149, D151, D162, D163, D171, D172, D173 |
| `H1b` | Low and high sampling rates give the same duty cycle | **Holds in the pilot** | `results/pilot/h1b.json` | D010, D018, D020, D038, D062, D063, D069, D075 |
| `H2` | Exertion frequency can be measured without first segmenting exertions | **Failed in the pilot** | `results/pilot/h2.json` | D005, D018, D020, D039, D040, D042, D046, D052, D058, D062, D088 |
| `H2a` | Spectral frequency and transition counting agree where both resolve | **Failed in the pilot** | `results/pilot/h2a.json` | D005, D018, D020, D039, D040, D042, D046, D052, D058, D062, D088 |
| `H2b` | Enough clips have a clear dominant cycle | **Holds in the pilot** | `results/pilot/h2b.json` | D005, D018, D020, D033, D039, D040, D042, D046, D052, D053, D058, D062, D088 |
| `H2c` | Hands are detected often enough and flow fails rarely enough | **Holds in the pilot** | `results/pilot/h2c.json` | D005, D018, D020, D022, D023, D024, D030, D037, D039, D040, D042, D044, D045, D046, D047, D052, D056, D058, D060, D061, D062, D065, D066, D088, D089, D092, D093, D094 |
| `H3` | The measured-draw median HAL falls within the comparison cohort's range | **Not tested** | `results/h3_plausibility.json` | D009, D014, D018, D020, D061, D088, D089, D092, D093 |
| `H4` | More exposure variation sits between sites than between people within a site | **Not tested** | `results/h4_variance.json` | D018, D053, D058, D061, D063, D064, D083, D087, D088, D089, D097 |
| `H5` | Clips are clustered enough that treating them as independent would understate spread | **Not tested** | `results/h5_design_effect.json` | D017, D018, D033, D061, D083, D088, D089, D097, D098 |
| `NC-dc` | Duty cycle separates factory work from non-factory work | **Not tested** | `results/nc_duty_cycle.json` | D092, D093, D094, D096, D122, D126, D138 |
| `NC-f` | The speed path separates factory work from kitchen work | **Not tested** | `results/nc_frequency.json` | D090, D091, D092, D093, D094, D096, D138 |
<!-- status:end -->

The registered claims were fixed before any corpus data were measured; the table says where
each stands. The pilot ran end to end. The table's verdicts are not corpus measurements, and
pilot-source records stay outside the tracked tree. Pilot-derived operational artifacts that
predate the withholding rule are disclosed below rather than hidden. No exposure value exists.

The pre-registration was committed before any code, and every change since is a dated decision
that quotes what it replaced (`docs/PRE-REGISTRATION.md`, `docs/DECISIONS-INDEX.md`). The
novelty check ran before the work began and cleared narrowly (`docs/SURVEY.md`). Operational
versions, wave names and the resume point live in `docs/HANDOFF.md`.

## Reproduce

The synthetic headline, Farneback and RAFT-small included, independently re-measures on
Linux x86_64 with Docker:

```
make replicate-semantic
```

Both reproduction lanes build the measured runtime inside the pinned container. For direct
script development outside the container only, the RAFT runtime is the locked `flow` extra:

```
pip install -c constraints.txt --extra-index-url https://download.pytorch.org/whl/cpu -e ".[flow]"
```

That installation is not a reproduction claim by itself. Arbitrary heterogeneous-host byte
reproduction is falsified for this stack and is not
claimed (D119): one completed hosted reproduction regenerated the protected artifact with
identical length and provenance but exactly one measurement scalar moved at one displayed
unit, and an earlier hosted run failed a small torch numerical probe before any inference.
A container pins userspace bytes, not CPUID, CPU vendor/model/stepping, microcode or cache
topology, and no fixed canonical runner exists. What independent replication establishes is
the scientific question: `make replicate-semantic` re-measures all seeds in an isolated copy
of the tracked tree under the pinned numerical runtime, never uses the carry-over RAFT path,
never writes to the immutable reference artifacts, and gates on the governed contract in
`scripts/semantic_reproduction_contract.json` — exact for structural, identity, count, seed,
model, weights and geometry-specification fields, and at most one least-significant displayed
unit for quantized scalar fields. Exact numerical-probe output hashes are not measurement
values: in this lane they are recorded as provenance, while their fixed inputs, shapes, byte
lengths, probe membership and every runtime control remain exact fail-closed controls. The one
governed exception is a spread statistic over coarser three-decimal per-seed inputs, whose
tolerance is the underlying input quantum because
that movement can mathematically propagate into the aggregate. The exception is never an
independent leafwise pass: the comparator recomputes mean, standard deviation, extrema and
counts exactly from per-seed rows inside each artifact, so an unexplained aggregate movement
fails. The D119 leaf tolerances predate the completed `f9504ba` replication outcome; D120's
consistency control and D121's diagnostic-probe lane correction are governed post-outcome
changes and are recorded as such. Every
tolerated movement is enumerated in the machine-readable report; semantic agreement is never
labelled byte reproduction. Generated figures and tables
are checked for pipeline consistency against the reference input bytes rather than demanded
byte-identical across numerically distinct hosts. `make reproduce` survives as the
machine-class-scoped byte-provenance lane: a pass is repeatability evidence for the machine
it ran on, nothing more.

Inside the pinned linux/amd64 userspace, the enumerated OpenCV, NumPy, ATen, oneDNN,
OpenBLAS/MKL, threading, hash-randomization and glibc/libm IFUNC controls are pinned
(D115, D116, D117) on a CPU meeting the x86-64-v2 baseline. There the glibc scalar
transcendentals are constrained to their SSE2 implementations and low vector libm selection
is constrained to the x86-64-v2 low-ISA boundary; this is not a claim that every CPU or
dependency dispatch mechanism is controlled. In the machine-class byte-provenance lane, fixed
bitwise numerical probes must match `scripts/canonical_numeric_probe_contract.json` before
evidence is written, and the torch probe runs as a separate preflight before any expensive sweep
and is re-verified before artifact write (D119); there any probe mismatch is a replication
refusal, not a reproducible result. The semantic lane is different by design (D121): it runs the
same controls first and still fails before measurement on import, crash, malformed output,
missing container or runtime controls, wrong torch version, failed thread/env/oneDNN/MKL/ATen/
OpenCV readbacks, changed fixed input bytes, probe membership, shape, dtype or byte length. If
the only exact-contract difference is a well-formed numerical output-hash mismatch, that mismatch
is written to the report as `proceed-with-exact-mismatch` provenance — never as an exact pass —
and measurement proceeds so the semantic comparator can adjudicate the scientific values.
Raw CPUID in dependencies, unexercised dispatch paths, MXCSR/FTZ/DAZ transient mutation, CPU
errata/emulation, and dependency behavior outside probe coverage remain outside the controlled
boundary. `make validate` stays offline, torch-free and container-free.
`docs/REPRODUCTION.md` records what has and has not yet been re-executed.

## Map

| | |
|---|---|
| What is committed before any result is seen | `docs/PRE-REGISTRATION.md` |
| The literature, and the novelty gate that stops the project | `docs/SURVEY.md` |
| Operational definitions the standards leave open | `docs/RUBRIC.md` |
| The protocol, stage by stage, with its cost | `docs/METHOD.md` |
| Every TLV input, and which are unobservable | `docs/COVERAGE.md` |
| Attacks on cyclegraph's own findings | `docs/RED-TEAM.md` |
| Why this measures people, and what that forbids | `docs/ETHICS.md` |
| Module boundaries and their seams | `docs/ARCHITECTURE.md` |
| Every record schema | `CONTRACTS.md` |
| Reproducing all of it | `docs/REPRODUCTION.md` |
| What is inherited, and from where | `docs/LINEAGE.md` |
| Decisions and what would reverse them | `docs/DECISIONS.md` |
| The generated index into the decision log; never edited by hand | `docs/DECISIONS-INDEX.md` |
| Where the work stands | `docs/HANDOFF.md` |
| Every printed README number's artifact binding | `README-NUMBERS.json` |
| Read-only hosted-copy verification, never part of offline validation | `scripts/check_hosted_copies.py` |
| What is blocked, and on what | `docs/BLOCKED.md` |
| The flow-gain benchmark, and what it cannot tell you | `docs/BENCHMARK_CARD.md` |
| The essay | `writing/flow-is-not-hand-speed.md` |
| The published dataset and harness | [huggingface.co/datasets/caiotheodoro/cyclegraph-flow-gain](https://huggingface.co/datasets/caiotheodoro/cyclegraph-flow-gain) |
| The Space, with the quiver panels and the gain curve | [huggingface.co/spaces/caiotheodoro/cyclegraph](https://huggingface.co/spaces/caiotheodoro/cyclegraph) |

**What the release deliberately withholds**, and each for its own reason: every pilot value
(D018); `results/decode_probe.json`, whose rates are over pilot-factory clips; and the
manipulation probe, because `docs/MODEL_CARD.md` says no model ships and because nothing in
either repository states whether `../vernier`'s judge labels may be redistributed. No
permission and no prohibition is an open question, not a licence. `docs/DECISIONS.md` D071.

## Citation

`CITATION.cff` carries the metadata. The paper is on [Zenodo](https://doi.org/10.5281/zenodo.24481779) and is not peer reviewed.

## Data and license

- Code and the committed results are `Apache-2.0` (`LICENSE`). No corpus frame, worker
  identifier or factory identifier is in this repository (`docs/ETHICS.md`, D018, D019). Pilot
  values are a different matter and this line used to deny them: a handful of pilot-derived
  operational figures and one fitted probe are tracked in git, withheld from the release
  trees only. The ones a scan for known field names and figures finds are listed with their decisions in
  `PILOT-VALUE-ALLOWLIST.txt`, and `make validate` fails on a new file of those shapes (D084).
  The scan is a tripwire, not a proof of absence: D087 records one file it had missed and
  what it still cannot see.

<details>
<summary><strong>The vendor's figure, the hosted copies, the paper and the post hoc artifacts</strong></summary>

- `results/vendor_claim.json` copies what the vendor's own public pages say about the
  active-manipulation figure, with the retrieval date and the card's hash. The corpus itself is the
  vendor's, gated, and released by them under Apache-2.0; that is their licence to grant and not
  a worker's consent (`docs/ETHICS.md`).
- The flow-gain dataset and the Space are on Hugging Face (linked in the map above). Their single-seed
  tables are corrected by `results/flow_gain_seeds.json`; the hosted copies were not edited. They
  also predate R6, so they remain stale external blockers until owner-authorized replacement is
  written and verified.
- The paper source and committed PDF (`paper/cyclegraph.tex`, `paper/cyclegraph.pdf`, built with
  `tectonic`) are the corrected in-tree working revision whose generated metadata is `paper-v2.1`
  in `.zenodo.json`. They are `CC BY 4.0`, with citation metadata in `CITATION.cff`. The Zenodo
  deposit reachable through [the concept DOI](https://doi.org/10.5281/zenodo.24481779) remains
  the older deposited version because no owner-authorized redeposit has occurred (D082; v1 was
  D077, v2 revamp and experiments in D078--D081). It is not peer reviewed. Replacing that deposit
  is an owner-only external blocker, as with the Hugging Face copies.
- Reproduce the synthetic paper headline with no corpus, no token and no GPU. On Linux x86_64
  with Docker, run `make replicate-semantic`; the command builds the pinned numerical container at the
  dependency pins the measurement used (D112, D116) and independently re-measures the full RAFT arm,
  gating on the governed semantic contract rather than arbitrary-host byte equality (D119, tightened by D120, probe-diagnostics corrected by D121). The
  measurement refuses outside that container rather than writing evidence with false runtime
  provenance. `make validate` and `make paper-check` check that the paper still says what the
  artifacts say. `docs/REPRODUCTION.md` has the measured outcomes of each command.
- Three artifacts were added after the deposited v2.0 paper and are **post hoc**. The deposited
  PDF was not rebuilt and does not cite them. The in-tree working revision was revised after R4/R5
  and cites `results/flow_gain_sparse.json` in its correction appendix; the other two remain outside
  the paper. `results/bootstrap_coverage.json` is a simulation of what the
  registered worker-level interval covers when factories differ (D083).
  `results/flow_gain_seed_intervals.json` puts seed-bootstrap intervals on the half-crossing,
  knee and floor, and `results/flow_gain_sparse.json` measures the sparse-tracking
  alternative that v2.0 of the paper advised without having tested; the advice is withdrawn
  (D086, `docs/RETRACTIONS.md` R4).

</details>

Apache-2.0.
