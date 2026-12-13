#!/bin/sh
# Build the pinned numerical operating-system boundary, then run independent semantic
# numerical replication inside it. This is not the byte-reproduction gate: hosted CI hardware
# is heterogeneous, and arbitrary heterogeneous-host byte equality is falsified for this
# stack (docs/DECISIONS.md D119). The machine-readable comparison report is written to the
# reports cache mounted at /out.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
IMAGE=cyclegraph-reproduce:canonical-cpu-v2
CACHE=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch
REPORTS=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/replication
RUN_STAMP=$(date -u +%Y%m%dT%H%M%SZ)-$$
OUT="$REPORTS/semantic/$RUN_STAMP"

git_clean() {
  env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
    GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_GLOBAL=/dev/null git --no-replace-objects -c core.fsmonitor=false "$@"
}

# No host-side worktree status/diff preflight runs here. Those Git commands can execute
# mutable local filter configuration while merely inspecting a dirty tree. Custody instead comes
# from cloning exact HEAD and auditing the fresh harness before any build or harness execution;
# dirty or ignored launcher-checkout state is simply not reproduction input.
if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: semantic replication requires Docker for the pinned numerical OS boundary." >&2
    exit 2
fi

mkdir -p "$CACHE" "$OUT"

HEAD_COMMIT=$(git_clean -C "$ROOT" rev-parse --verify 'HEAD^{commit}') || {
    echo "REFUSING: semantic replication launcher cannot resolve the exact HEAD commit." >&2
    exit 2
}
HARNESS_PARENT=$(mktemp -d "${TMPDIR:-/tmp}/cyclegraph-semantic-harness.XXXXXX")
HARNESS="$HARNESS_PARENT/repo"
cleanup() {
    if [ -n "${HARNESS_PARENT:-}" ] && [ -d "$HARNESS_PARENT" ]; then
        rm -rf "$HARNESS_PARENT"
    fi
}
trap cleanup EXIT

# The replication driver never executes the mutable source checkout in place. Clone exact
# HEAD into a fresh harness worktree and audit every regular file against pinned blob identity;
# ignored bytecode/extension payloads and mutable-index state cannot become harness code.
git_clean clone --no-local --no-checkout --quiet "$ROOT" "$HARNESS"
git_clean -C "$HARNESS" checkout --quiet --detach "$HEAD_COMMIT"
AUDIT_SCRIPT="$HARNESS_PARENT/audit_exact_worktree.py"
git_clean -C "$ROOT" cat-file blob "$HEAD_COMMIT:scripts/audit_exact_worktree.py" > "$AUDIT_SCRIPT" || {
    echo "REFUSING: exact audit helper is absent from the pinned HEAD commit." >&2
    exit 2
}
env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" python3 -I -S "$AUDIT_SCRIPT" "$HARNESS" "$HEAD_COMMIT"

# Build from the audited harness rather than the mutable launcher checkout. Image content is
# therefore governed by the same exact committed-byte boundary as the executed harness.
IMAGE_ID_FILE="$HARNESS_PARENT/image.id"
docker build --iidfile "$IMAGE_ID_FILE" -f "$HARNESS/Dockerfile.reproduce" -t "$IMAGE" "$HARNESS"
IMAGE_ID=$(cat "$IMAGE_ID_FILE")
IMAGE_REPO_DIGESTS=$(docker image inspect --format '{{json .RepoDigests}}' "$IMAGE_ID")

echo "semantic replication evidence directory: $OUT" >&2
run_container() {
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        -e HOME=/tmp \
        -e TORCH_HOME=/torch-home \
        -e GIT_OPTIONAL_LOCKS=0 \
        -e PYTHONDONTWRITEBYTECODE=1 \
        -e CYCLEGRAPH_REPRO_IMAGE_ID="$IMAGE_ID" \
        -e CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS="$IMAGE_REPO_DIGESTS" \
        -v "$HARNESS:/work:ro" \
        -v "$CACHE:/torch-home" \
        -v "$OUT:/out" \
        -w /work \
        "$IMAGE_ID" python scripts/replicate_semantic.py --report-out /out/semantic_replication_report.json
}

if run_container; then
    status=0
else
    status=$?
fi
exit "$status"
