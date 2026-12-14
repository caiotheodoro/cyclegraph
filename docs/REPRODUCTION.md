# Reproduction

How a third party re-runs this end to end. The standard cyclegraph applies to a vendor's
measurement applies here first: if this document does not let a stranger obtain commensurable
numbers, the project has failed on its own terms.

**Current state: parts of the synthetic instrument check regenerate, and the corpus
measurement does not exist.** The dated execution status of the RAFT-inclusive exact headline
reproduction is recorded in this file rather than duplicated here. No exposure value has been
computed, so there is no corpus number to reproduce (`docs/BLOCKED.md`). The pilot's verdicts
are published as pass or fail and its values are withheld, so a third party can rebuild the
card from the tree but cannot audit the pilot (`docs/DECISIONS.md` D018, D085).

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

## Synthetic headline reproduction

There are two lanes, and they are not the same claim (D119). The primary command is
`make replicate-semantic`: independent numerical replication gated by the governed
contract in `scripts/semantic_reproduction_contract.json` (D119 leaf tolerances, with the
D120 post-outcome aggregate/per-seed consistency tightening). The byte-exact command is
`make reproduce`, and after D119 it is machine-class-scoped provenance only: arbitrary
heterogeneous-host byte equality is falsified for this stack and is not claimed, byte
equality is at most repeatability evidence for the machine class it is measured on, and no
fixed canonical runner currently exists. Both require Docker on Linux x86_64. No host
torch, OpenCV, NumPy or flow-extra installation is required: the numerical runtime is built
inside the pinned container. The first run needs network access for the immutable base image,
the pinned Python wheels, and the RAFT weights; the weight hash is checked against the artifact.

```sh
make replicate-semantic   # independent numerical replication under the governed contract
make reproduce            # machine-class-scoped byte provenance; not a portability claim
```

Neither lane ever writes to the real protected artifacts: the reference bytes are immutable
evidence, regeneration happens in an isolated copy, and semantic agreement is never labelled
byte reproduction. The semantic lane writes a machine-readable comparison report enumerating
every tolerated movement, the byte-equality provenance flags, the sanitized host fingerprint,
the torch preflight diagnostics, exact-probe-contract provenance, strict input-tree status,
immutable `HEAD` extraction custody, and checkpoint-preflight outcome; CI uploads that report pass
or fail. In this lane exact numerical-probe output hashes are diagnostics, not measurement
values: a well-formed output-hash mismatch is reported as `proceed-with-exact-mismatch`, never
as an exact pass, while fixed-input, shape, byte-length, probe-membership and runtime-control
failures still stop before measurement.

**Operating-system and numerical-kernel scope (D115, D116).** Exact reproduction is pinned to
the immutable linux/amd64 image digest recorded in `Dockerfile.reproduce` and in the artifact's
`numerical_runtime.container` object: Python 3.11.18 on glibc 2.36. The reason is structural,
not preferential: the artifact embeds the generating torch build's version string verbatim,
PyTorch publishes no `+cpu` macOS wheel, and the pinned wheels dynamically use the operating
system's libm/libc implementation. CPU-feature controls alone cannot make those bytes portable.
The container writes an exact marker, and the measurement refuses before sweeping when that
marker is absent or wrong.

Inside that operating-system boundary, D116 and D117 pin the enumerated floating-point
execution controls and refuse CPUs below the declared x86-64-v2 baseline. The artifact records
`numerical_runtime`; the measurement refuses to write byte-reproduction evidence outside the
environment and container; and `make reproduce` supplies the environment to the measurement
and downstream generators. The pinned boundary disables OpenCV SIMD above its SSE3 baseline,
disables OpenCV IPP rather than leaving it to host selection, disables NumPy SIMD above
x86-64-v2, sets ATen to its default CPU capability with a runtime readback, caps oneDNN at
SSE41, pins MKL conditional numerical reproducibility to SSE4.2, pins OpenBLAS to its Nehalem
kernel architecture, fixes OpenMP/MKL/OpenBLAS/NumExpr, OpenCV and torch threading to one,
fixes Python hash randomization as a process-level input, and applies the exact glibc
`glibc.cpu.hwcaps` negative mask recorded in `scripts/canonical_numeric_runtime.py` and the
image boundary.

The glibc claim is exact but narrow. On accepted x86-64-v2 hosts the mask constrains glibc's
scalar double-precision transcendentals to their SSE2 implementations. SSE4.1 is deliberately
not masked: it is part of the x86-64-v2 floor, so the low `_ZGVb` vector-libm selection is the
x86-64-v2 low-ISA boundary rather than a universal SSE2 vector baseline.
`MathVec_Prefer_No_AVX512` is a real libmvec preference input, but it is dominated because
both AVX512F and AVX512DQ are masked. This is not a claim that every CPU or dependency
dispatch mechanism is controlled. Raw CPUID in dependencies, unexercised dispatch paths,
MXCSR/FTZ/DAZ transient mutation, CPU errata/emulation, and dependency behavior outside probe
coverage remain residual boundary risks.

`scripts/canonical_numeric_probe_contract.json` is therefore part of the reproduction
boundary. Fixed bitwise probes cover scalar libm, NumPy ufuncs, projection geometry,
rendering, OpenCV Farneback flow, small torch convolution/GEMM/reduction/interpolation and
arithmetic kernels, and behavioral subnormal/rounding cases. They are run before measurement
and again immediately before artifact serialization; torch probes run after torch capability,
threading and deterministic readbacks and before RAFT inference. Input and output bytes are
hashed bitwise, with dtype, shape, endianness, memory order, exact byte lengths and NaN-payload
preservation declared in the contract. In the byte lane a missing contract, changed input or
output hash, wrong shape/dtype/length, absent key or exception refuses the run before evidence
is written. The torch probe is not a full RAFT inference probe. After D119 the torch probe also
runs as a separate-process preflight before any Farneback sweep work — the pre-D119 ordering
coupled torch verification to RAFT weight loading and so discovered hosted torch
incompatibilities only after the expensive non-torch sweep — and it is re-verified in-process
after inference but before artifact write, with per-component diagnostic hashes (convolution,
GEMM/reduction, interpolation, arithmetic) and a sanitized host fingerprint recorded in the
replication report. After D121 the semantic preflight is explicitly diagnostic rather than a
silent byte gate: import failure, crash, malformed or absent output, wrong torch version, missing
canonical container/runtime controls, failed thread/env/oneDNN/MKL/ATen/OpenCV readbacks, changed
fixed input bytes, probe membership, output byte length, dtype, shape, endianness, memory-order
metadata or probe schema still fail before measurement. A well-formed numerical output-hash
mismatch alone is recorded as exact-contract provenance (`proceed-with-exact-mismatch`, never an
exact pass) and measurement proceeds to the semantic comparator. These probes are fail-closed
tripwires over exercised paths, not proof that all dependency dispatch is controlled, they cannot
detect a transient numerical-state change introduced and undone between the two probe runs, and a
probe pass is never proof of full RAFT bitwise portability. Final protected-artifact byte equality
remains the ultimate gate of the machine-class byte lane only; it is not the CI gate and not a
portability claim (D119).

Both drivers first resolve the exact `HEAD` commit in the launcher checkout, create a fresh
private `--no-local` clone of that commit, check it out detached, and audit every committed
regular-file byte, mode and path before any harness execution or image build. The audit helper
is itself read as pinned blob bytes from the exact commit and executed with isolated Python, site processing disabled and a reduced
bootstrap environment outside every mutable import path. The launcher checkout's dirty, staged, ignored or untracked
content is therefore non-input by construction. There is deliberately no host-side `git
status`/`git diff` clean-tree preflight: repository-local filter configuration can execute
during ordinary content inspection, so executable status machinery is not part of launcher
input custody. The image build context is the audited harness clone; the mutable launcher
checkout is not mounted as `/work`, and no linked-worktree common-git overlay exists. Docker
is launched by the immutable image ID written by `docker build --iidfile`, not by a mutable
tag that can be re-resolved between build and run. Build tags are unique to commit and
invocation because overwriting one shared tag can make the just-built digest unavailable in
the local image store before launch.

Inside the container, each driver repeats its closed-world source check over the fresh audited
harness before measurement: any dirty tracked file, staged change, status anomaly, or
non-ignored untracked path in that harness is refused. The isolated measurement tree is then
extracted member-by-member from immutable `git archive HEAD` bytes rather than copied from the
editable working tree, so even a bypassed or defective status check cannot carry dirty
implementation bytes into measurement. The byte driver records the extraction revision,
archive hash, per-file input manifest hash and per-file hashes in its execution record. It
hashes every protected artifact, verifies the extracted protected copies byte-for-byte against
the clean baseline and then deletes the isolated protected copies so they must be regenerated.
After the sweep the byte driver re-checks the harness source state and requires `HEAD` still
to be the recorded extraction revision, so a concurrent source or revision change cannot be
admitted as clean checkout reproduction merely because the isolated copy itself was immutable.
The full Farneback and RAFT-small seed sweeps run there with no carry-over arm, followed by the
seed intervals, README figures, generated paper tables and Zenodo metadata. The real
protected artifacts are read before and after but are never rewrite targets. The byte lane
(`make reproduce`) exits nonzero unless every regenerated protected artifact matches the real
artifact's sha256 and exact byte length; mutation, omission and appended bytes all fail, and a
pass is repeatability evidence for the machine it ran on. The semantic lane
(`make replicate-semantic`) instead gates on the governed numerical-agreement contract:
structural, identity, count, seed, model, weights and geometry-specification fields compare
exactly, and quantized scalar fields tolerate at most one least-significant displayed unit
with the tolerance justified per field in `scripts/semantic_reproduction_contract.json`. The
single governed exception is a spread statistic over coarser three-decimal per-seed inputs,
whose tolerance is the underlying input quantum because that movement can mathematically
propagate into the aggregate. That exception is structurally controlled rather than leafwise:
the comparator recomputes mean, standard deviation, extrema and counts exactly from per-seed
rows inside each artifact, so an aggregate movement without the corresponding per-seed
derivation fails. Missing or extra keys, absent tolerances, NaN, type changes, inconsistent
derived spreads and comparator errors all fail closed. Its
downstream-consistency check re-runs the figure, table, interval and metadata generators over
the immutable reference input bytes and requires the pure downstream outputs to regenerate
byte-identically, so a figure difference on a numerically distinct host is exactly explained by
an enumerated tolerated scalar movement rather than hidden or demanded away.

Validation remains deliberately torch-free and container-free; the replication targets are what
exercise the flow runtime.

**Input-custody and execution-audit correction, 2026-12-12 (D131):** the reproduction machinery now
uses the strict clean-tree refusal and immutable `HEAD` extraction described above, and both
lanes preflight the RAFT checkpoint against the committed artifact's `weights_sha256` before
spending the sweep. Under the D176 checkpoint boundary, acquisition is only an explicit
preflight act outside the measurement container; absent or wrong checkpoint bytes refuse the
run, the measurement container has no network capability, and the verified cache mounts
read-only. On the canonical Linux boundary the cache root, `hub`, `checkpoints` and final
checkpoint path are admitted as a descriptor-pinned non-symlink chain; symlinked cache
components refuse admission and preflight writes cannot be redirected through them. The byte
container wrapper mounts a persistent evidence directory outside the
read-only repository. For every invocation
the byte driver preserves complete raw stdout/stderr byte logs for each regeneration command
plus a machine-readable `execution-record.json` containing input custody, command exit codes,
log hashes and byte lengths, durations, protected before/after fingerprints, the sanitized host
fingerprint and the verdict.
The record deliberately does not copy the process environment because environments can carry
secrets. Such a record is implementation-generated execution evidence, not independent
verification; independent verification means auditor inspection or an independently controlled
regeneration, and targeted cell regeneration is not full-grid evidence. The earlier
implementation-reported full equality pass for the rejected input-custody machinery is not
incorporated as governed evidence here because its complete raw equality logs were not
preserved. No corrected-driver full regeneration pass is claimed by this documentation
correction, and any future pass remains machine-class-scoped repeatability evidence only: not
arbitrary-host byte equality, not macOS evidence, and not a scientific, exposure or corpus
measurement claim.

**Custody hardening, 2026-12-12 (D134):** the D131 extraction is additionally bound to exact
replacement-ref-disabled commit/tree/blob identity: every regular archive file must verify as
the committed git blob object, and export-ignore/export-subst transformations fail closed.
Both lane reports carry exact source commit/tree/object-format, declared/local container-image
and canonical-environment identity in addition to the sanitized host fingerprint; local image identity is machine-local provenance,
not independent image-construction proof. The semantic comparison contract is read from the
committed-input extraction rather than mutable checkout bytes. Direct protected seeds, interval
and figure writers refuse protected-output aliases outside the isolated capability boundary;
byte evidence stays outside the repository input tree; semantic reports and byte execution
records use no-replace write-once emission and refuse protected/tracked-input aliases; and the
semantic wrapper writes in a fresh per-run report directory. These are machinery controls
validated by focused synthetic negative controls only. No corrected-custody end-to-end byte or
semantic lane execution is claimed here, no historical artifact or measured value is edited,
and the trusted-entrypoint/host-git/Docker/object-database residual remains explicit.

**Evidence hardening, 2026-12-13 (D175, D176, D177, D178, D179):** canonical measurement subprocesses
are now closed-world rather than ambient copies with overrides. Only explicitly allowlisted
operational variables pass through, canonical numerical controls dominate collisions, and
environment admission evidence records secret-free digests/counts rather than variable values.
The wrappers pass Docker-inspected config, rootfs and metadata identity for the exact immutable
image object launched, with environment/label values represented by digest and length rather than
published in evidence and Docker engine identity recorded as builder-environment provenance;
schema-v2 machine-class evidence also records package/wheel metadata
digests, expanded sanitized host identity and start/end host-fingerprint stability. Python
distributions are version-pinned and installed metadata/RECORD digests are recorded, but
upstream wheel bytes are not hash-locked in `constraints.txt`; package evidence is local-image
provenance, not independent supply-chain proof. The base image digest, kernel, hypervisor and
physical hardware remain residuals: they are fingerprinted or declared, not independently
proven from inside the container. Strict custody JSON rejects
duplicate keys recursively, non-UTF8 input, nonstandard non-finite constants, overflowing
float literals, integer literals beyond the canonical parser's fixed 4300-digit
representability boundary, and inputs exceeding Python's parser nesting-depth boundary; the
semantic contract remains hash-pinned with overlapping/shadowing rules rejected, its schema is
closed to unknown keys, and no tolerance byte changed. The canonical probe contract, container
marker and torch preflight records use the same strict measurement-admission boundary. The
comparator outcome schema checker refuses well-formed non-object JSON as a typed schema
failure rather than crashing on attribute access.
Validation gates likewise fail closed when scanned text or the deposited PDF cannot be
inspected, and a retracted wording is excused only by withdrawal language carrying the exact
numbered retraction label rather than a withdrawal coupled only to a different label; coordinated
or plural parenthesized label lists count only when the withdrawal grammar couples the whole list.
D180 closes the machine-class schema further: shared source/image/environment evidence requires exact
key sets and typed integer schema versions, custody blob membership is exact, source object IDs match
the declared Git object-format length, sentinel engine identity is not a version, malformed image
config is redacted and invalid for pass admission, and arbitrary config keys are digest-bound rather
than copied. Parser-representable oversized integers that the float64 scoring boundary cannot
evaluate as finite are typed comparator artifact failures rather than untyped admission crashes.
Wrapper-supplied machine-evidence JSON is admitted through the strict custody JSON parser, and machine evidence emission refuses non-finite numeric values rather than emitting nonstandard JSON.
D180 also closes validation admission gaps found by the same probes: negated or selective
withdrawal prose is not a retraction excuse, invisible format characters do not split scanned
withdrawn wording, standard YAML explicit/anchored pilot-key spellings are scanned, malformed
CSV/TSV input becomes typed fail-closed evidence rather than an uncaught parser exception, and
allowlisted pilot files are bound to the exact bytes accounted for by sha256. D181 closes the next
verification round's residuals: lane evidence emission itself refuses non-finite JSON and machine-class pass admission rejects in-memory values that cannot serialize as strict custody JSON, malformed
image `Env`/`Labels` shapes and unexpected rootfs/metadata members are invalid rather than
pass-admissible, output-path validation and writing use one canonical target with typed canonicalization failures, negation before a
withdrawal verb is not an excuse, multiline/commented YAML explicit keys are scanned, mixed-type
seed-scan entries are typed failures before sorting, and finite-overflowing recomputation is typed
schema/audit failure evidence rather than a traceback. D182 closes the following round: YAML `\xNN`
key spellings are scanned, Unicode format/whitespace and HTML character-reference spellings do not hide exact pilot figures; UTF-8 structured keys are not cleared by opaque image/media suffixes,
malformed JSON `\uXXXX` keys are scanned lexically, fullwidth hyphen line splits are joined,
post-target predicates and ambiguous/selective retraction coordination do
not excuse a hit, the retraction control file is itself tracked-regular input, PDF text extraction
is bounded, redacted image-config
and host/machine/environment evidence are closed-shape admission objects with internal key/digest/count
and rootfs recomputation consistency without recursion escape; absent numerical package rows, duplicate repository
digests and nonempty canonical-runtime mismatches are not pass-admissible; complete lane records also enforce exact pass verdicts,
empty failures, stable complete host fingerprints whose start/end bytes recompute as consistent, and machine-class/nonclaim boundaries; platform-unavailable host probes are explicit absence evidence rather than validation-host type failures; comparator rows enforce
exact numeric types, nonnegative vector-norm recoveries and CoTracker endpoint-median consistency;
probe contracts enforce exact governed metadata values; withdrawal excuses require positive grammatical coupling
with consistent distinct-label plural lists and no further exact-label reference or explicit continued-validity/contrastive
clause after the list; validation control files are admitted as tracked
regular UTF-8 inputs with duplicate allowlist paths rejected; validation Git enumeration is isolated from
ambient repository-selection/config/fsmonitor state; HTML-decoded Unicode marks/control-use characters do
not split exact visible text, PDF dehyphenation covers Unicode dash punctuation, flow-mapping explicit YAML
keys are scanned, unhashable hostile comparator values are typed schema failures; non-JSON serialization
failures are typed refusals, comparator/probe numeric constants use exact-type equality rather
than Python boolean/float equality, null-only and backslash-continuation YAML explicit keys are scanned,
modal/conditional/partial withdrawal wordings and malformed or count-inconsistent coordination do not excuse a hit,
machine-evidence runtime corroboration facts must match the canonical contract rather than merely carrying an empty mismatch list,
track-metrics objects are closed to their exact registered keys, cyclic auxiliary objects are not finite JSON evidence,
probe descriptors use their declared vocabulary before exact contract comparison, byte-lane probe verification shape-admits actual readbacks before comparison,
sentence punctuation and commonplace intervening adverbs do not launder a later direct denial or continued-validity qualification of a withdrawal, while mere citation of the retraction record remains admissible,
probe input-schema comparison uses exact JSON types, exact-figure whitespace scanning collapses repeated/CRLF whitespace, ordinary future/intent withdrawal phrasing is not a completed withdrawal, semantic comparison diagnostic/movement rows and downstream artifact membership are closed to producer shapes, host fingerprints reject internally inconsistent homogeneity/container-marker facts and require an exact canonical container marker, input custody cross-binds custody-input blob paths/object identities to source identity,
repository digest names use the declared grammar, cyclic machine evidence is a typed admission failure rather than an equality-comparison crash, copied torch contract digests must agree within preflight provenance, byte-equality booleans must agree with their paired artifact digests in semantic and downstream rows, impossible CPU affinity/topology combinations are rejected, heterogeneous CPU identity value sets must contain the first processor's scalar value, scheduled/future `is to withdraw` wording is not completed withdrawal, rescinded withdrawal or continued accurate/correct validity is not an excuse, comment lines inside multiline block/flow YAML explicit keys are scanned, comparator seed/count recomputation uses recursive exact-type equality, verb-object withdrawal denials invalidate excuses, RAFT acquisition refuses dangling or otherwise invalid non-absent cache entries before download, and checkpoint inspection reads at most one byte beyond the registered length before length rejection. Semantic evidence now also requires the exact governed semantic contract digest and canonical numerical-probe contract digest rather than merely well-formed hexadecimal digests; the canonical probe contract is a custody-input blob, torch exact-probe mismatch rows must correspond to the actual readback against the pinned reference with all non-output control fields exact, copied artifact probe diagnostics must match their comparison-row sources byte for byte, semantic comparison side paths must be canonical absolute paths, distinct and path-segment-bound to their artifact, and tolerated movement/diagnostic rows must match the pinned semantic contract's patterns, tolerances and justifications while remaining nonzero and inside tolerance. RAFT cache parent-chain custody is validated before an absent leaf can trigger acquisition, CPU topology value-set cardinality may not exceed the visible processor count, CRLF YAML explicit null/continuation spellings are scanned, and later direct withdrawal denial or rescission wording includes contractions, perfect-tense participles, label-first rescissions and direct same-sentence denials without an arbitrary short character window. Comparator outcome audit also exact-types registered top-level seed/frame/bootstrap constants, producer-float measurement leaves, wall-clock execution readbacks and nested asset/licence evidence leaves, applies exact numeric-type identity before quantized semantic tolerance comparison and exact recursive equality for protected-artifact numerical-runtime/torch-probe admission, uses shape-validated cycle/memoization-safe recursive equality, exact-types semantic derived spread/count consistency, and scans block-sequence forms inside explicit YAML keys. Non-finite intended/planned/future-in-the-past withdrawal wording, split non-finite infinitives, matrix-clause denials, malformed subject-verb number agreement and bare count/label coordination mismatches are not completed withdrawals. Byte-lane lane/command duration evidence requires floating-point producer readbacks; the closed semantic-lane schema has no duration or command-row leaves at this head, so any future producer timing leaf in either lane must use the same exact JSON floating-point typing. Pre-measurement licence-attestation custody uses exact recursive JSON type equality for governed nested scope/upstream evidence, semantic byte-equal comparison rows may not carry nonzero movement or diagnostic difference rows, semantic derived-spread source rows use exact producer-float leaf types, and the conservative pilot scan applies NFKC compatibility normalization and covers the indented subtree of verified anchored/tagged, sequence, bare-dash continuation and block-scalar YAML explicit-key spellings. D184 closes full lane-record operational custody shapes as well: a pass may not carry arbitrary strings or objects in input-tree status, RAFT preflight, input custody, command rows, protected fingerprints, probe provenance, semantic comparisons or downstream consistency; critical digest/count/path/object shapes and pass-internal consistency are validated before success. D188 further requires custody entries to reconstruct the claimed regular-file Git tree by pure content addressing, scans flow YAML explicit keys with quote/comment/bracket awareness, applies NFKC after conservative JSON/YAML Unicode escape decoding for pilot keys and figures, rejects qualified partial/provisional/tentative withdrawal wordings as non-completions, and evaluates later direct withdrawal reversals without a fixed-radius blind spot. These lane-record and lexical checks are internal consistency controls, not independent proof of host time, command output, object-database truth, measurement correctness or natural-language meaning. The gates remain
lexical tripwires, not natural-language proof or a complete YAML parser. D179 further requires a passing byte or semantic lane to carry a
complete schema-v2 evidence object for its exact lane; malformed or incomplete evidence turns
an otherwise positive numerical comparison into `fail-machine-class-evidence-incomplete`, and
success is printed only after that admission.
Probe reference/readback entries have exact shape admission before comparison, and comparator
artifact finiteness checking is iterative so deeply nested hostile payloads remain typed schema
failures. Tracked-file enumeration is NUL-delimited and fail-closed; missing, symlinked or
nonregular scan inputs are typed failures, UTF-8 text is scanned even under binary-looking
suffixes, every tracked PDF is scanned, PDF extraction is checked raw and dehyphenated, and
opaque non-UTF8 image/model/archive bytes remain a documented lexical-scanner residual rather
than clearance of UTF-8 text by suffix. Pilot-field readers catch JSON Unicode escapes, YAML Unicode escape spellings, unspaced YAML flow mappings and UTF-8 BOMs;
semantically valid JSON beyond the scanner parser boundary is an uninspectable-input failure.
D189 further requires the canonical numerical probe contract bytes themselves to hash to the
governed pin before use, adjudicates semantic movement tolerance with independently recomputed
exact decimal differences rather than binary-rounded producer rows, bounds YAML explicit-key
scanning with typed failure at the work boundary, scans valid non-delimiting-colon explicit
keys, separates PDF container bytes from the checked extracted text layer, rejects malformed
bare-count subject coordination and negative/evidential/modal/attributed withdrawal forms, invalidates
nominal/unwithdrawn/modal-negative/continued-in-force reversals, and prevents shared in-memory
object references from masking depth violations in both machine-evidence admission and canonical
probe JSON shape validation. D190 further exact-types scalar/container custody values, bounds CPU
model-name cardinality by visible processor count, rejects imperative/quoted/malformed withdrawal
actor forms, covers pending/incapacity/nominal/operative reversal wording, scans render-invisible
HTML/Markdown split variants (including empty inline links/images, inline images and simple hidden or
non-rendered element content), and strips decoded invisible control characters from pilot keys while
preserving raw NUL parser-boundary evidence. D191 further binds every command-log path to one byte/digest identity, requires the empty-byte digest for zero-byte logs, exact-types comparator pre-write JSON admission, scans basic nonempty Markdown link/code/strikethrough/emphasis and quoted-attribute or bogus-comment HTML boundaries, CSS-comment/escape hidden-element spellings, NFKC retraction spellings, and simple YAML anchor/alias keys without erasing malformed visible prose, scans compact YAML flow-sequence explicit keys and standard control escapes, and corrects standing-withdrawal polarity plus irregular-past/pending/nominal/continued-validity reversals. D193 further requires exact attribute/CSS-declaration parsing for hidden-element classification with nested depth-tracked close matching, scans SVG foreign-content CDATA text, scans extracted PDF text layers in the pilot-value gate, expands tagged YAML anchor spellings, rejects impossible NUL/surrogate custody pathnames as typed failures, lstats every parent directory component for symlink custody, keeps explicit-key/tag scanning near-linear, enforces counted-lead copula discipline and inversion/nominal-incapacity withdrawal reversal, and discloses the pre-merge decision-renumbering custody defect without further editing. D194 further applies browser-order CSS cascade with quoted-string-aware declaration splitting and first-duplicate attributes, visibility-override and hidden-paragraph auto-close approximation, end-of-hiding for unlexable tag-shaped openers, empty-PDF-text-layer refusal and hyphen-joining scan variants, Unicode hyphen folding, typed oversized-anchor failures, linear YAML explicit-key scanning, and modal-adverb withdrawal reversal closure. D195 further models CSS string escapes, unclosed-comment termination and invalid-declaration dropping, ancestor-implied inline closure, end-of-input explicit-key windows, U+2212/U+2043 PDF hyphen reconstruction, comma-parenthetical/active-rescission/that-clause withdrawal reversal closure, and typed huge-integer admission failures. D196 further unifies CSS comment/string tokenization, ends hidden content at unmatched end tags at any inner depth, expands multiline anchor scalars, types huge-duration custody failures, and closes direct-occurrence and scheduled-withdrawal reversal families. These are machinery controls, not new measurement evidence.

**Execution status, 2026-12-10 D117 correction:** the D116 execution record is
historical evidence for the pre-glibc-probe boundary only; it does not adjudicate the corrected
boundary. Under D117 the first corrected-container measurement execution failed closed before
RAFT inference or artifact write because the probe repeated PyTorch's one-shot interop-thread
setter after the loader had already set the same canonical value; no protected artifact bytes
were mutated. After that harness-ordering defect was corrected and regression-tested, the full
measurement regeneration completed at 2026-12-10T04:30:44.262198995Z with `rc=0` after 2599
seconds. The fixed workload was unchanged: 20 texture seeds times 47 Farneback sweep points, or
940 Farneback measurements, and 11 RAFT-small seeds times nine translations, or 99 CPU
inferences. `results/flow_gain_glibc_correction_delta.json` is the machine-readable exact
scalar-leaf delta against the pre-correction artifact: zero measurement scalar leaves differ,
and the 706 additions are glibc/probe provenance rather than measurement movement. The
seed-interval artifact, both README figures, every generated paper-table file and `.zenodo.json`
regenerated byte-identically. Exact protected before/after hashes are disclosed in
`docs/DECISIONS.md` D118. Exactly one `TZ=Asia/Tokyo make reproduce` invocation was then
run to completion under this corrected D117 boundary, from 2026-12-10T04:40:50.981363779Z to
2026-12-10T04:40:58.217325777Z. It exited nonzero after 8 seconds before the reproduction image
build or any numerical container execution: Docker Hub returned `429 Too Many Requests` while
BuildKit resolved the already digest-pinned `python:3.11.18-slim-bookworm` base-image metadata.
No retry was run. This infrastructure failure is not a numerical mismatch and does not adjudicate
protected-artifact byte equality either way; a corrected-boundary `make reproduce` pass is
therefore not claimed. The earlier D116 pass must not be read as current-boundary evidence. Any
future result, pass or fail, is one machine's execution evidence rather than independent
replication, and any numerical mismatch remains a finding to investigate rather than a reason to
weaken the comparison.

**Execution status, 2026-12-10 D119 correction:** arbitrary heterogeneous-host byte
reproduction is falsified and withdrawn as a claim. The hosted evidence is twofold: an
earlier hosted exact-reproduction run failed a small torch numerical probe before any RAFT
inference, after the sweep, because torch verification was coupled to RAFT weight loading;
and one completed hosted reproduction regenerated the protected artifact with identical byte
length and identical provenance but exactly one measurement scalar moved at one displayed
unit. Neither result is a measurement-outcome change, and no protected artifact bytes were
or will be edited in response: the correction is governance (the claim narrows), engineering
(probe ordering and diagnostics), and a separately governed scientific lane. Byte equality
is at most machine-class-scoped provenance, no fixed canonical runner currently exists, the
hosted CI lane is converted to independent semantic numerical replication under the
contract in `scripts/semantic_reproduction_contract.json`, subsequently tightened by D120,
and its machine-readable report is uploaded pass or fail. The issue requirement of a green
arbitrary-host byte-byte CI reproduce job is honestly blocked as infeasible rather than
silently satisfied. A semantic replication pass on one hosted runner is one independent
host sample of numerical agreement within the contract; it is not byte reproduction and is
never a portability theorem.

**Execution status, 2026-12-10 D120 correction:** D120 is a post-outcome correction written
after adversarial verification of `f9504ba` and after that lane's completed local replication
evidence was inspected. It does not rewrite D119 or claim retroactive pre-outcome governance:
the D119 leaf tolerances were authored before that outcome, while the D120 aggregate/per-seed
consistency control is a governed tightening written afterward. The completed `f9504ba`
report is execution evidence for that head's measurement numerics under the contract then in
force, not validation of the corrected probe or comparator code. Measurement-generation code
is unchanged by D120, so no new full measurement sample is claimed from the correction.

**Execution status, 2026-12-10 D121 correction:** a hosted semantic run inside the pinned
container failed before measurement on an AMD EPYC host because the fixed torch probe's exact
output hash differed from the Intel reference. That failure exposed an implementation
contradiction, not a scientific measurement failure: D119/D120 made the semantic comparator
the scientific gate, while exact probe bytes are host-dependent provenance. D121 separates the
lanes explicitly. The byte lane remains exact and fail-closed. The semantic lane records such
an output-hash mismatch as `proceed-with-exact-mismatch` provenance, still fails before
measurement on control, fixed-input, structural, malformed-output, crash or wrong-version
failures, and then lets the semantic comparator adjudicate measurement numerics. No corrected-
driver end-to-end replication is claimed here; this status is a governance and engineering
correction validated by focused negative controls, not a new full measurement sample.

`constraints.txt` was regenerated with the prior lock as an input constraint. The package pins
outside the flow dependency closure are unchanged; the added lines are torch, torchvision and
their transitive dependencies, and no `nvidia-*` package is locked. Linux uses `+cpu` wheels.
PyTorch publishes no separate `+cpu` wheel for macOS, so the lock uses the ordinary macOS wheel
there; that is not evidence of CUDA contamination because macOS wheels do not carry CUDA. These
pins are inputs to the container build; they are not a substitute for the container boundary.

## The free path — $0, no token, no network after install

```
git clone <this repo> && cd cyclegraph          # full history; a shallow clone fails a gate
pip install -c constraints.txt -e ".[dev,corpus,signal,cycles,exposure,estimation]"
make validate
```

CI runs that validation lane on `ubuntu-latest` and `macos-latest`, each under `TZ=UTC` and
`TZ=Asia/Tokyo`; the retired `macos-14` label is deliberately absent because a cancelled
runner is not evidence. The hosted replication lane is the Ubuntu semantic lane described
above. There is no hosted macOS byte-reproduce job: exact byte reproduction is Linux x86_64
and machine-class scoped (D115, D119), so such a job could only encode a refusal or a claim
the evidence does not support.

For direct script development outside the container only, install the measured RAFT runtime
through the locked `flow` extra:

```sh
pip install -c constraints.txt --extra-index-url https://download.pytorch.org/whl/cpu -e ".[flow]"
```

This host installation is not the reproduction lane: both reproduction lanes build the runtime
inside the pinned container. `make validate` stays torch-free.

`make validate` runs the privacy gate, the placeholder gate, the checks in
`scripts/validate.py` (cited paths, the frozen pre-registration, the tracked-tree pilot-value
gate among them), `scripts/refresh_card.py --check`, the test suite, `mypy --strict`, and a
deterministic ruff gate (`ruff check --select E4,E7,E9,F src scripts tests`). The extras are
the ones `.github/workflows/ci.yml` installs. Validation is offline and torch-free;
`make reproduce` is the separate exact-reproduction target for the synthetic flow headline.
`pip install -e ".[dev]"`, which this file used to give,
does not install OpenCV or scikit-learn and fails at collection.

The gated lint surface is exact and deterministic: `E4` (import formatting that can hide a
module boundary), `E7` (comparison syntax), `E9` (syntax/instantiation failures) and Pyflakes
`F` over `src`, `scripts` and `tests`. At the base it found 17 findings: 16 deliberate
sys.path-following imports without a named `E402` exception and one ambiguous loop variable.
Each exception now names its rule, and the variable is renamed. The full advisory
`ruff check .` surface is deliberately still outside validation; it is dominated by style and
hygiene classes such as stale `noqa` markers, import ordering, executable-bit and modernization
findings, whose conversion would be broad unrelated churn rather than artifact correctness.

Complete single-file artifacts generated by the repository scripts, including measurement and
probe JSON, generated paper tables and figures, export metadata and release staging files, are
written through `scripts/artifact_io.py`'s atomic flush/fsync/rename boundary. The fitted probe
head and EPIC texture frames use its binary counterpart, so an interrupted or failed write
leaves the prior complete artifact byte-for-byte in place rather than a truncated replacement.
The documented exception is the intentionally append-only resumable stream family (detector,
labeller and shard manifest rows); those streams are not whole-file artifacts, and their
wholesale resume rewrites use the same atomic boundary. The corrected pilot/probe gate paths
treat an empty manifest or a zero pair denominator as a refusal or a failed gate, never as a
vacuous pass, and the refusing paths write no replacement artifact.

### The instrument check

```
python3 scripts/export_paper_tables.py --check              # the paper's macros still match
python3 scripts/summarise_seed_intervals.py --check         # seed-bootstrap intervals, post hoc
python3 scripts/refresh_card.py --check                     # the card is what the tree rebuilds
```

- The Farneback-only `--raft-seeds 0` path remains only a development probe inside the
  canonical container/runtime. Outside that boundary the measurement refuses before writing
  rather than recording false container provenance. When it does run it re-measures the
  Farneback arms and **keeps** the RAFT arm already in `results/flow_gain_seeds.json`,
  printing that it did. Before D086's pass the same command dropped the `raft` key and the
  next command died on a `KeyError`.
- Historical partial evidence: run on 2026-12-01 in a scratch copy of the tree before the
  D116 numerical-kernel correction, the first command took about three quarters of an hour on
  eight cores shared with other jobs, the second exited 0, and the rewritten
  `results/flow_gain_seeds.json` differed from the then-committed one in **one value by one
  unit in the fourth decimal** (D086). That drift is why the development path is not the byte
  gate. Under D116 the protected-artifact byte gate is exact on the pinned numerical runtime,
  and after D119 it is machine-class-scoped provenance only; ad-hoc approximate agreement is
  useful for development but is never reproduction, and the only numerical-agreement evidence
  is the governed semantic contract of D119 as tightened by D120 and lane-corrected by D121.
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
  them. `pool --check` compares the records to the tracked file. `pool` refuses nonzero and
  writes nothing when the record population is empty, has no annotated census samples, or has
  no scored probe-arm samples; partial input remains explicit in the pooled missing-input
  counts. VISOR is CC BY-NC 4.0 and nothing from it is redistributed.
  `python3 scripts/power_controls.py` rewrites
  `results/power_controls.json` and needs no data.
  `python3 scripts/measure_visor_alignment_power.py` rewrites
  `results/visor_alignment_power.json` (D138); it is deterministic synthetic machinery and
  opens no VISOR input.
  `python3 scripts/probe_access.py` rewrites `results/access_probe.json` (five requests, no
  token). `python3 scripts/judge_negative_control.py` rewrites `results/nc_frequency.json`
  and `results/nc_duty_cycle.json` from `results/factory_side.json` (written by
  `scripts/score_hal.py --aggregate`) and the control side files; with no factory side both
  are `UNTESTED` and say why. `python3 scripts/compare_label_sources.py` writes
  `results/pilot/h1a.json` from two label files over the pilot manifest.
- The RAFT arms need the locked `flow` extra (torch and torchvision; CPU wheels are enough),
  installed with the direct-development command above. D112 corrects the old reading of D022
  that kept this runtime outside packaging. `results/flow_gain_seeds.json` records the RAFT
  torch version, checkpoint sha256, torch execution readbacks and torch numerical-probe
  readbacks. The dated execution-status
  paragraph above says when the complete protected-artifact gate last passed; these provenance
  fields are necessary inputs to that gate and are not independently a reproduction execution.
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
