# cyclegraph — orientation for agents and reviewers

`README.md` is the argument. This file is the operating rules.

cyclegraph reads a dataset vendor's per-frame quality metric as an occupational-exposure
primitive, and measures the corpus that way. The corpus is `builddotai/Egocentric-10K`:
10,000 hours, 2,153 workers published and 2,144 shipped (`../vernier/docs/UPSTREAM-FINDINGS.md`
F12), 85 factories, 192,903 clips.

**Current state (2026-12-06):** pre-registration v1.7.0, contracts v1.6. W1 cleared; W2 landed and
reviewed (D020); W3 closed on a one-factory pilot (D061, D069), whose values are never published
(D018) and whose verdicts are in `MEASUREMENT_CARD.json`; W9 published the synthetic instrument
work (D071). The corpus measurement is blocked on cost (`docs/BLOCKED.md`) and no exposure value
exists. `paper/cyclegraph.tex` is the short paper on the instrument check; D076 records it and the
three single-seed claims retracted in `docs/RETRACTIONS.md`. `docs/SURVEY.md`'s two unopened
reviews stay `[S]` and load-bearing on nothing.

**Added 2026-12-01 (D083 to D087), all post hoc, nothing registered changed:** a factory-level
interval printed beside the registered one, whose simulated coverage is 0.93 at 85 factories and
0.83 at five (`results/bootstrap_coverage.json`); a tracked-tree pilot-value gate in
`scripts/validate.py` with `PILOT-VALUE-ALLOWLIST.txt`, which is a tripwire for known field
names and figures in JSON, CSV, TSV and YAML and not a proof of absence; a pass-or-fail ledger
(`results/pilot_verdicts.json`) from which the card rebuilds, copied from the card and
unaudited; a sparse-tracking arm labelled "mixed" (`docs/RETRACTIONS.md` R4). Rule 3 below
says pilot values never leave `results/`; D084 records that some pilot-derived operational
figures were already tracked and public before the gate existed.

**Added 2026-12-02 (D090, D091), post hoc, nothing registered changed:** a one-plane control
shows Farneback's gain collapse needs no depth discontinuity (`results/flow_gain_controls.json`,
`docs/RETRACTIONS.md` R5), and a bounded instrument check on eight public EPIC-KITCHENS-100
videos (`results/epic_instrument.json`) finds hand displacement reaches the collapse band in a
few percent of instants and does not show the under-report at the pipeline's own frame
interval. It is not NC-f, which stays `UNTESTED`, and it is not exposure evidence.

**Added 2026-12-03 (D092, D093), post hoc, nothing registered changed:** the three verdict
files that had readers and no writer now have producers (`scripts/judge_negative_control.py`,
`scripts/compare_label_sources.py`), and `scripts/score_hal.py --aggregate` refuses an
unfinished label stage and an unregistered or edited draw. The control side of NC-f was
measured alone on 28 public EPIC-KITCHENS-100 videos (`results/epic_control_side.json`): it
reads low and almost entirely outside the mapping's fitted range, the speed path does not
separate repetitive from other kitchen activity, and two free label sources disagree past
H1a's bound. NC-f, NC-dc and H1a stay `UNTESTED` because the factory corpus refuses an
unauthenticated request (`results/access_probe.json`).

**Added 2026-12-04 (D094 to D096), all post hoc, nothing registered changed:** R4 and R5 are
withdrawn in the paper source, the README, the coverage table and the Space's sources, and
`scripts/validate.py` has a `retracted-claims` gate over `RETRACTED-PHRASES.txt`; add a
retraction's published wording to that list in the commit that adds the retraction. The
deposited PDF and the hosted card and Space still carry the withdrawn statements (D095). A
manual-reference check on public VISOR masks and contact labels ran under a protocol fixed
first; its own alignment check did not pass, so `results/visor_manual_reference.json` carries
numbers and no reading, and D093's clause neither fired nor was discharged (D096).
`results/power_controls.json` says what the control rules can detect.

**Added 2026-12-06 (D097, D098), pre-corpus amendments:** worker weighting and complementary
suppression are implemented. D098 then corrected D097's finite-corpus wording before any
corpus measurement: published rows are measured-draw estimands, not design-based estimates
of unmeasured clips or workers, because the allocation is not a registered probability
design, inclusion weights are not computed, and workers with no eligible clips have zero
inclusion probability. Factory-size terciles are derived only from the whole pinned-release
frame manifest hash-bound to the draw, never from workers observed in the sample. Worker-
weighted rows carry explicit null design-contrast fields rather than a degenerate 1.0.

## The claim

Build AI's *active manipulation* figure is hypothesized to proxy duty cycle; the mapping is
unvalidated and `docs/RED-TEAM.md` A3 stays open and fatal. Duty cycle is a primary input to
the ACGIH TLV for Hand Activity Level. If that proxy hypothesis held and anyone measured the
corpus that way, it *would be* the largest hand-activity dataset assembled — and no ergonomics
work has read it, because every published video-ergonomics system is third-person and RULA/REBA
are ill-posed from a head-mounted camera.

## Rules in force from the first commit

**1. Pre-registration is binding.** `docs/PRE-REGISTRATION.md` is never edited. A change
after the freeze is a dated `docs/DECISIONS.md` entry carrying a reversal clause, plus an
`## Amendments` entry quoting the prior value. A deviation recorded is a limitation; a
deviation unrecorded is misconduct.

**2. No transcribed numbers.** Every figure in prose cites the file that produces it. This
applies to `MEASUREMENT_CARD.json` and to any generated card equally.

**3. Nothing is reported at an identifiable unit or below the floor.** Worker and factory
are variance units, never reporting units; the only unit between corpus and nothing is a
factory-size tercile that clears the D019 k-anonymity floor. This is not a preference —
`docs/ETHICS.md` is the reason, and `docs/ARCHITECTURE.md` names the seam where it would
leak. A module that can emit a per-worker, per-factory or sub-floor number is a defect
regardless of whether anything calls it. Pilot values never leave `results/`.

**4. Unobservable inputs are reported absent, never estimated.** Peak force cannot be read
from video. A plausible-looking imputation would convert a stated gap into a hidden error,
and the TLV would then be wrong in a direction nobody could audit.

**5. Literature claims carry `[V]` or `[S]`.** `[V]` means the primary source was opened.
`[S]` means a search summary only, and `[S]` is never load-bearing. vernier's survey
recorded a claim that dissolved on contact with the paper; the tag is what caught it.

**6. `docs/private/` never leaves the machine.** Run `make privacy-gate` before any commit.

## What is deliberately published as a weakness

- **No expert agreement statistic.** No ergonomist scored a sample. The instrument is
  unvalidated against professional assessment and says so in the README, not a footnote.
- **Peak force absent**, so the full TLV is never computed — only its HAL axis.
- **Plausibility is not agreement.** Comparison against published HAL distributions is
  directional evidence and is labelled as such wherever it appears.
- **Both frequency-axis inputs are proxies.** Spectral frequency is bout frequency, a lower
  bound on exertion frequency; hand speed is optical flow after ego-motion subtraction, with
  the failure modes `docs/RED-TEAM.md` A11/A14/A15 name.
- **One vendor, one corpus, one modality.**

## Order of work

`docs/SURVEY.md` gated everything and cleared on 2026-09-05. `docs/PRE-REGISTRATION.md` is
at v1.7.0. W2 and W3 landed. Next, when money allows (`docs/BLOCKED.md`): `make manifest` →
`make signal` → `make cycles` → `make hal` → `make estimate` → `make card`.

`docs/WAVES.md` carries the ordering constraints that are not negotiable.

## Verify

```
make validate
```

Offline validation also gates the public traceability surface: the README status table is
regenerated from `MEASUREMENT_CARD.json` by `scripts/readme_status.py`, every printed README
number is bound in `README-NUMBERS.json` by `scripts/check_readme_numbers.py`, and
`docs/DECISIONS-INDEX.md` is regenerated by `scripts/decision_index.py`. The hosted-copy
checker is read-only and network-dependent, so it is never part of `make validate`; a passing
record is evidence only after owner-authorized external correction, not before.

There are two reproduction lanes, and they are not interchangeable. `make replicate-semantic`
is the independent semantic numerical-replication lane for the RAFT-inclusive synthetic
headline inside the pinned container and canonical numerical-kernel runtime, gated by the
governed contract in `scripts/semantic_reproduction_contract.json` (D119, D120, D121).
`make reproduce` is the machine-class-scoped byte-provenance lane: it builds the pinned
numerical container, re-runs the headline and fails if any protected artifact differs, and a
pass is repeatability evidence for the machine it ran on, nothing more. Arbitrary
heterogeneous-host byte equality is falsified and not claimed (D119). Exact reproduction is
pinned to the artifact's declared container and canonical numerical-kernel runtime
(D115, D116); other runtimes are refused loudly before measurement, and validation stays
offline, torch-free and container-free.

## Map

| | |
|---|---|
| What is committed before any result is seen | `docs/PRE-REGISTRATION.md` |
| The literature, and the novelty gate | `docs/SURVEY.md` |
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
| Read-only hosted-copy verification, never evidence before external correction | `scripts/check_hosted_copies.py` |

Apache-2.0.
