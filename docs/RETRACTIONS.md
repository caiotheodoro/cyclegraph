# Retractions

Committed empty at W0, before there was anything to retract. It is not empty now.

The file exists first so that retracting costs nothing structural later. A project that adds
a retractions document only once it needs one has already made the decision harder than it
should be.

## What goes here

Any published claim of this project's that is later found wrong, with: the claim as
published, what was actually true, how it was found, and what changed so it would be caught
earlier next time. Entries are appended and never edited.

The sibling precedent is `reconforge`, whose README still leads with its headline and
retracts it in a box directly underneath — a pre-registered across-seed test fired, and the
spread was 2.86× the claimed margin. That is the standard: the retraction sits with the
claim, not in a footnote.

## Entries

The first three entries, all dated 2026-11-23, are the same defect: a claim read off one
texture seed.
`scripts/measure_flow_gain_seeds.py` repeated the sweep over 20 seeds (11 for RAFT-small) and
`results/flow_gain_seeds.json` holds the result. Seed 11 reproduces the published curves exactly
at all four decode widths (`tests/test_paper.py`), so none of the earlier numbers is wrong as a
record of that seed. What was wrong is what each was taken to show. The essay
`writing/flow-is-not-hand-speed.md`, the Hugging Face dataset card and the Space were published
before this and carry the single-seed reading; the essay now opens with a correction, and the
paper (`paper/cyclegraph.tex`) carries the seed spread.

### R1. "Gain falls off a cliff between 22.8 and 34.2 px"

**As published** (essay, benchmark card, dataset card): gain holds near one, falls off a cliff
between two grid points and lands on a shelf. **What is true:** the shelf is real and survives
the seeds. The cliff is a transition whose location depends on the texture. On a fine grid across
it the half-way crossing varies by several pixels between seeds, and 7 of 20 seeds are
already below 0.9 at 22.8 px, where the published seed reads 0.99. **How found:** the seed sweep,
run to give every number a spread. **What changed:** a seed arm, a gate tying it to the published
file, and a paper that quotes the spread.

### R2. "960x540 is a measured optimum; 1920x1080 does worse than 480x270"

**As published:** the decode-resolution table, one seed, read as an optimum. **What is true:** at
the same physical motion the seed ranges of 480x270 and 960x540 overlap almost entirely, so no
optimum is shown. 1920x1080 does fall at a lower physical speed than 480x270, as claimed, but so
does 1440x810, and the grid is too coarse above 480 to say how the crossing scales with the hand
box. The decode choice in D050 was made on this table. **What changed:** D050's reasoning is
unchanged where it rests on the physical speed at which the larger decodes collapse, and does not
stand where it rests on 960x540 beating 480x270.

### R3. "RAFT-small holds full gain at 34.2 px where Farneback has collapsed"

**As published:** RAFT-small 0.9738 against Farneback 0.2024 at 34.181 px. **What is true:** over
the seeds RAFT-small's mean gain there is 0.80, with a range of 0.58 to 0.97. RAFT-small does cross
one half later than Farneback, with non-overlapping ranges on the same grid, and lands on the same
shelf. "Holds full gain" was a seed 11 statement.

One entry dated 2026-12-01, of a different kind: not a number read off one seed, but a
recommendation printed with no measurement under it.

### R4. "Prefer sparse keypoint tracking over box-median dense flow"

**As published** (`paper/cyclegraph.tex`, the third practical rule in the conclusion, and the
deposited PDF): on wide-angle head-mounted cameras, prefer sparse keypoint tracking or
global-matching methods when inter-frame hand displacement approaches a third of the hand box
width. **What is true:** no sparse tracker had been run on the harness when that was written.
One now has. In `results/flow_gain_sparse.json`, four pyramidal Lucas-Kanade configurations
over 20 seeds all end on the same background shelf as dense flow by 68.0 px, none holds a
gain of 0.9 through that point on any seed, and none abstains anywhere, forward-backward
check included. The check delays the transition by about one grid point. The artifact's own
pre-stated rule labels the outcome "mixed", not "collapses", because one configuration is
still above one half at 45.5 px. The global-matching half of the sentence remains untested.
**What this does not establish:** that sparse tracking fails on real video. The renderer's
hand is a fixed window, not a travelling object, and that handicaps any tracker that follows
features (`docs/DECISIONS.md` D086). The retraction is of the recommendation's standing, not
a claim of the opposite. **How found:** an outside review asked what the rule rested on.
**What changed:** the measurement exists and is tested; the paper and the PDF are not
edited, because the deposit is fixed (D082) and nothing here rebuilt it. A reader of the
paper should treat the third rule as untested advice.

One entry dated 2026-12-02, again of a different kind: a mechanism stated more strongly than
the controls behind it allowed.

### R5. "The crossing is governed by the velocity discontinuity across the hand-box boundary"

**As published** (`paper/cyclegraph.tex`, the abstract, and the sentence after the
static-camera control that the crossing is governed by the relative velocity jump "rather than
absolute hand displacement alone"; the same reading in `docs/COVERAGE.md`, where dense flow
"smooths across the hand/background depth discontinuity once the hand's displacement exceeds
its window"). **What is true, for Farneback:** the gain collapses with no discontinuity in
the scene at all. `results/flow_gain_controls.json` repeats the 960x540 sweep over 20 seeds
with the background moved to the hand's own distance, so the whole frame translates as one
plane and the velocity jump is zero. On the published texture the mean gain at 45.5 px is
then 0.25 and all 20 seeds are below one half; the half-crossing moves from a mean of 29.4 px
with two planes to 35.6 px with one. So the discontinuity brings the crossing forward by a
few pixels and is not what causes it: Farneback with these parameters stops following a
uniform translation somewhere between 34 and 46 px, which is a search-range limit. The same
holds on three other texture families in that file, with the single-plane crossing between
31 and 44 px in the mean. **What still stands:** the shelf. With two planes the gain settles
near the depth ratio and stays there through 133 px; with one plane it keeps falling and
settles nowhere, so the reading of the shelf as the background's motion is supported by this
control, not weakened. **What this does not establish:** anything about RAFT or DIS, which
were not run on one plane, or about real video. **How found:** an outside reviewer rendered
one plane on seven seeds and saw the collapse; `docs/DECISIONS.md` D090 fixed the reading
before the 20-seed run, and this entry is what that reading requires. **What changed:**
`sweep` and `gain_curve` take the scene's distances and a texture, so a one-plane control
is one argument and not a patched module; the measurement is tracked and tested. The paper
and the PDF are not edited, because the deposit is fixed (D082). A reader should take the
Farneback crossing as a search-range limit that a discontinuity moves earlier, and the
"governed by" sentence as shown only for the direction of the shift.

### Note, 2026-12-04: where R4 and R5 now reach

R4 and R5 above say the paper and its PDF are not edited. That is true of the deposited
PDF and is no longer true of this tree. `paper/cyclegraph.tex` and `paper/cyclegraph.pdf`
were revised to withdraw both statements and to carry a corrections paragraph in the
appendix, and the README, the coverage table, the Space's sources and three docstrings were
brought into line (`docs/DECISIONS.md` D095). The entries above are left as written. The
deposited PDF, the hosted dataset card and the hosted Space still carry the withdrawn
statements until the owner republishes them. `scripts/validate.py`'s `retracted-claims`
gate now fails on the published wordings anywhere else in the tracked tree.

One entry dated 2026-12-11, of the simplest kind: a prose claim left standing after its own
control had refuted it.

### R6. "The knee is unchanged either way"

**As published** (`writing/flow-is-not-hand-speed.md`, in the honest-limits paragraph, and the
same claim in `src/cyclegraph/signal/gain.py` as "The knee is unaffected; the floor's value is
not."): under a static camera and an independently moving hand, the estimator's crossing or
knee would not move even though the depth-ratio shelf would vanish. **What is true:** the
stationary background does remove the depth-ratio shelf, but it does not leave the crossing
unchanged. D079's matched static-camera, moving-hand arm (`results/flow_gain_v2.json`)
measured an earlier half-crossing for every estimator when the background was stationary.
What sets the crossing is not established by that arm; R5 separately withdraws the stronger
boundary-discontinuity mechanism for Farneback. **What still stands:** the depth-ratio shelf
under ego-motion and D079's direct observation of background capture there. **What this does
not establish:** anything about real factory video, a validated mitigation, or the exposure
pipeline, none of which this correction measures. **How found:** a post-merge documentation
audit compared the surviving prose with D079 and found the refuted invariance sentence still
standing. **What changed:** the essay and the harness comment are corrected in place without
denying that the static-camera measurement exists; the exact published wordings are added to
`RETRACTED-PHRASES.txt`; regression tests cover the gate and the corrected source. The hosted
Zenodo deposit, Hugging Face dataset card and Space are not updated by this correction and
remain stale external blockers until owner-authorized republication is verified.
