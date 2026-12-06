# Reproduction

How a third party re-runs this end to end. The standard cyclegraph applies to a vendor's
measurement applies here first: if this document does not let a stranger obtain commensurable
numbers, the project has failed on its own terms.

**Current state: the synthetic instrument check reproduces; the corpus measurement does not
exist.** The flow-gain artifacts under `results/` and the paper's tables regenerate on a CPU
with no token (below). No exposure value has been computed, so there is no corpus number to
reproduce (`docs/BLOCKED.md`). The pilot's verdicts are published as pass or fail and its
values are withheld, so a third party can rebuild the card from the tree but cannot audit the
pilot (`docs/DECISIONS.md` D018, D085).

## Prerequisites

- Python 3.11 (`.python-version`). `constraints.txt` is resolved for 3.11 and later, and CI
  runs 3.11 only; the measured outcomes below are on 3.11.
- `pdftotext` (`poppler-utils`) for the tests that read the committed PDF. Without it they
  skip, and a skip is a check that did not run; CI installs it and fails on any skip.
- `ffmpeg` on `PATH`, built with `https` and `tls` protocol support. Check with
  `ffmpeg -protocols | grep -E 'https|subfile'`; the corpus path needs both.
- For anything touching the corpus: a Hugging Face token with `builddotai/Egocentric-10K`'s
  terms accepted. The dataset is gated. Put it in `.env`; see `.env.example`. The token is
  read-only, is never committed (`make privacy-gate` and `.gitignore`), and should be
  rotated at `huggingface.co/settings/tokens` after the corpus reads are done or if it was
  ever pasted anywhere other than `.env`.
- For E6 onward: nothing to buy. The HAL mappings are the two open, peer-reviewed equations
  in `docs/SURVEY.md` S3, transcribed into `src/cyclegraph/exposure/hal.py` with golden
  tests against the papers' table cells.

## The free path — $0, no token, no network after install

```
git clone <this repo> && cd cyclegraph          # full history; a shallow clone fails a gate
pip install -c constraints.txt -e ".[dev,corpus,signal,cycles,exposure,estimation]"
make validate
```

`make validate` runs the privacy gate, the placeholder gate, the nine checks in
`scripts/validate.py` (cited paths, the frozen pre-registration, the tracked-tree pilot-value
gate among them), `scripts/refresh_card.py --check`, the test suite and `mypy --strict`. The
extras are the ones `.github/workflows/ci.yml` installs. `pip install -e ".[dev]"`, which
this file used to give, does not install OpenCV or scikit-learn and fails at collection.

### The instrument check

```
python3 scripts/measure_flow_gain_seeds.py --raft-seeds 0   # Farneback arms; CPU, see below
python3 scripts/export_paper_tables.py --check              # the paper's macros still match
python3 scripts/summarise_seed_intervals.py --check         # seed-bootstrap intervals, post hoc
python3 scripts/refresh_card.py --check                     # the card is what the tree rebuilds
```

- `--raft-seeds 0` re-measures the Farneback arms and **keeps** the RAFT arm already in
  `results/flow_gain_seeds.json`, printing that it did. Before D086's pass the same command
  dropped the `raft` key and the next command died on a `KeyError`.
- Run on 2026-12-01 in a scratch copy of the tree: the first command took about three
  quarters of an hour on eight cores shared with other jobs, the second exited 0, and the
  rewritten `results/flow_gain_seeds.json` differed from the committed one in **one value by
  one unit in the fourth decimal** (D086). Expect agreement to the last stored digit, not a
  byte-identical file.
- **The one-plane control and the EPIC check (D090, D091), post hoc.**
  `python3 scripts/measure_flow_gain_controls.py` rewrites `results/flow_gain_controls.json`
  in about a quarter of an hour of CPU. `python3 scripts/measure_epic_instrument.py draw`,
  then `fetch`, `measure`, `textures` and `summarise`, rewrite `results/epic_instrument.json`;
  this needs network, `ffmpeg`, about 4 GB of disk under `results/epic_instrument` (untracked)
  and about an hour and a half of CPU, and each step resumes. The videos are under a
  non-commercial licence and are not redistributed. The tests read the tracked artifacts and
  need none of this.
- **The control side of the frequency control and the verdict producers (D092, D093), post
  hoc.** `python3 scripts/score_control.py run`, then `summarise`, rewrite
  `results/epic_control_side.json`. `run` needs network, `ffmpeg`, torch and transformers for
  the frozen `facebook/dinov2-small` features, and scikit-learn 1.8.0 for the
  tracked probe head, which is the version the head was pickled under and is not the version
  `constraints.txt` pins; it fetches one video at a time, deletes each after measuring it, writes
  one record per video under `results/epic_control` (untracked) and resumes; `--shard k/n`
  splits the draw across processes. It reads the D090 draw at
  `results/epic_instrument/draw.json`, which `scripts/measure_epic_instrument.py draw`
  rewrites. The observed effort is in the artifact's `effort` block.
  `python3 scripts/measure_manual_reference.py list`, then `census`, `probe` and `pool`,
  rewrite `results/visor_manual_reference.json` (D094, D096, post hoc). `census` fetches
  about 1.8 GB of annotations and detections one video at a time and needs OpenCV and
  numpy; `probe` fetches 31 frame archives, about 2.8 GB, and needs torch, transformers and
  the scikit-learn version above; both delete what they fetch, write one record per video
  under `results/visor_reference` (untracked) and resume, and `--shard k --of n` splits
  them. `pool --check` compares the records to the tracked file. VISOR is CC BY-NC 4.0 and
  nothing from it is redistributed. `python3 scripts/power_controls.py` rewrites
  `results/power_controls.json` and needs no data.
  `python3 scripts/probe_access.py` rewrites `results/access_probe.json` (five requests, no
  token). `python3 scripts/judge_negative_control.py` rewrites `results/nc_frequency.json`
  and `results/nc_duty_cycle.json` from `results/factory_side.json` (written by
  `scripts/score_hal.py --aggregate`) and the control side files; with no factory side both
  are `UNTESTED` and say why. `python3 scripts/compare_label_sources.py` writes
  `results/pilot/h1a.json` from two label files over the pilot manifest.
- The RAFT arms need `pip install -r requirements-flow.txt` (torch and torchvision, CPU
  wheels are enough). They are not a declared extra (`docs/DECISIONS.md` D022). The file's
  header says which versions were run by whom; the artifacts written before it do not record
  the versions that produced them, which is a gap this document cannot close after the fact.
- `python3 scripts/measure_bootstrap_coverage.py` and
  `python3 scripts/measure_flow_gain_sparse.py` regenerate the two post hoc artifacts
  (D083, D086); a few minutes and about a quarter of an hour on eight cores.
- The paper is not rebuilt by any of this. `make paper` needs `tectonic` exactly 0.15.0;
  it fixes `SOURCE_DATE_EPOCH` and the committed PDF carries that pinned date.
  `make paper-check` compares the committed sources with the artifacts and needs nothing.

Farneback and the sparse trackers are OpenCV code, and their output can depend on the build
and the machine. `constraints.txt` pins the build the post hoc artifacts were written with;
`tests/test_flow_gain_sparse.py` holds exact equality only on that build and a tolerance on
the sub-knee points otherwise.

## Compute

- **Corpus reads** (E1, E2): any machine with `ffmpeg` and network. No GPU.
- **Probe** (E3): **not a GPU stage, measured.** The labeller is bounded by ffmpeg decode
  and frame preprocessing; on a `g5.2xlarge` the GPU sat at 0% while four workers managed ~53
  frames/s between them, and one process on an Apple Silicon laptop matched that at 45–49
  frames/s for nothing. The pilot is 97 clips and 462,437 instants, not the ~1.7M this line
  used to estimate. Rent nothing for it. `docs/METHOD.md` E3 carries the numbers.
- **Detector and flow** (E3): GPU, on **AWS through the CLI** — a single `g5.xlarge`
  (A10G, 24 GB) for the detector and RAFT-small flow; unmeasured, because 100DOH's weights
  are unobtainable (`docs/DECISIONS.md` D037) and no detector has run. Use a spot instance
  with checkpointed progress, not a long-lived box. Launch, run the stage, pull `results/` down, terminate. `AWS_PROFILE`/`AWS_REGION` in
  `.env` name the account; nothing in this repository provisions infrastructure, and the
  instance does not need the HF token beyond the corpus reads it performs.
- **Judge** (E3 calibration subset): the sibling's self-hosted Qwen3-VL route
  (`../vernier/docs/METHOD.md`), or any OpenAI-compatible endpoint via `OPENAI_BASE_URL`.
- **Everything after E3**: CPU, minutes.

**Who builds.** The author does not run W3+ themself; the stages are specified in
`docs/METHOD.md`, the exit conditions in `docs/WAVES.md`, and the resume point in
`docs/HANDOFF.md`. Whoever runs a stage records its measured cost beside the estimate.

## The paid path

Costs are estimates under stated assumptions until each stage runs; `docs/METHOD.md` carries
the assumption beside each figure and replaces it with a measured value as it lands.

```
make manifest FACTORY=factory_001    # E1. Negligible: shard index reads only.
make signal                          # E2+E3. ~1.7M frames for the pilot factory.
make cycles                          # E5. Negligible.
make hal                             # E6. Published equations; docs/DECISIONS.md D013.
make estimate                        # E8. Minutes.
make card                            # E9. Exits nonzero while the verdict is NOT_VERIFIED.
```

Every stage that is not written yet fails loudly with a pointer to the wave that lands it.
That is deliberate — a stage that silently no-ops is how a pipeline comes to look finished
before it is.

## Known footguns

- **`make hal` and every stage before it need corpus records that are not in the tree.** The
  code for each stage is written and tested on synthetic fixtures; what is missing is the
  paid run (`docs/BLOCKED.md`), so the paid path below is unexercised end to end.
- **Two within-draw resampling widths come out of `scripts/score_hal.py`.** The registered
  one resamples composite worker clusters and decides H5 for the measured-draw estimand. The
  second resamples factories, is a post hoc heterogeneity contrast with the row's own clip
  or worker contribution weights, and is not a confidence interval for unmeasured release
  units (D098). `results/bootstrap_coverage.json` is a synthetic superpopulation simulation;
  it is not validation of either production row under the narrowed estimand.
- **The evaluation release will not work.** Its `frame_id` carries no clip linkage, so no
  duty cycle can be computed from it. Use the raw release. `docs/DECISIONS.md` D011.
- **A shallow clone breaks the ordering check.** `git log --diff-filter=A` needs full
  history to show that every document predates the first `src/` file.
- **Re-pinning the corpus revision invalidates every stored record.** `corpus_rev` is on the
  record for exactly this reason; records from two revisions are never pooled, and the
  pipeline will refuse rather than mix them.
- **Reproducing the numbers does not reproduce the validation.** There is none. No
  ergonomist scored this corpus, and running these commands successfully does not change
  that. `docs/COVERAGE.md`.
