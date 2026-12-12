#!/bin/sh
# Build the pinned numerical operating-system boundary, then reproduce inside it.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
IMAGE=cyclegraph-reproduce:canonical-cpu-v2
CACHE=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch
EVIDENCE=${CYCLEGRAPH_REPRODUCE_EVIDENCE_DIR:-${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/reproduction-evidence}

git_clean() {
  env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
    GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_GLOBAL=/dev/null git --no-replace-objects -c core.fsmonitor=false "$@"
}

# Cheap host-side custody refusal before even a container build is spent. The in-container
# driver repeats the complete check and, more importantly, extracts immutable HEAD bytes; this
# preflight only avoids spending packaging work on a tree that cannot be reproduction input.
if ! git_clean -C "$ROOT" diff --quiet HEAD -- >/dev/null 2>&1 || \
   ! git_clean -C "$ROOT" diff --cached --quiet HEAD -- >/dev/null 2>&1; then
    echo "REFUSING: exact reproduction requires the tracked source tree to equal HEAD exactly." >&2
    exit 2
fi
STATUS=$(git_clean -C "$ROOT" status --porcelain=v1 --untracked-files=all 2>/dev/null) || {
    echo "REFUSING: git status failed; input custody cannot be audited." >&2
    exit 2
}
if [ -n "$STATUS" ]; then
    echo "REFUSING: exact reproduction requires a clean non-ignored tree with no staged or untracked input." >&2
    exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: exact reproduction requires Docker for the pinned numerical OS boundary." >&2
    exit 2
fi

mkdir -p "$CACHE" "$EVIDENCE"

HEAD_COMMIT=$(git_clean -C "$ROOT" rev-parse --verify 'HEAD^{commit}') || {
    echo "REFUSING: reproduction launcher cannot resolve the exact HEAD commit." >&2
    exit 2
}
HARNESS_PARENT=$(mktemp -d "${TMPDIR:-/tmp}/cyclegraph-reproduce-harness.XXXXXX")
HARNESS="$HARNESS_PARENT/repo"
cleanup() {
    if [ -n "${HARNESS_PARENT:-}" ] && [ -d "$HARNESS_PARENT" ]; then
        rm -rf "$HARNESS_PARENT"
    fi
}
trap cleanup EXIT

# The reproduction driver never executes the mutable source checkout in place. Clone exact
# HEAD into a fresh harness worktree and audit every regular file against pinned blob identity;
# ignored bytecode/extension payloads and mutable-index state cannot become harness code.
git_clean clone --no-local --no-checkout --quiet "$ROOT" "$HARNESS"
git_clean -C "$HARNESS" checkout --quiet --detach "$HEAD_COMMIT"
AUDIT_SCRIPT="$HARNESS_PARENT/audit_exact_worktree.py"
git_clean -C "$ROOT" cat-file blob "$HEAD_COMMIT:scripts/audit_exact_worktree.py" > "$AUDIT_SCRIPT" || {
    echo "REFUSING: exact audit helper is absent from the pinned HEAD commit." >&2
    exit 2
}
python3 -I "$AUDIT_SCRIPT" "$HARNESS" "$HEAD_COMMIT"

# Build from the audited harness rather than the mutable launcher checkout. Image content is
# therefore governed by the same exact committed-byte boundary as the executed harness.
docker build -f "$HARNESS/Dockerfile.reproduce" -t "$IMAGE" "$HARNESS"
IMAGE_ID=$(docker image inspect --format '{{.Id}}' "$IMAGE")
IMAGE_REPO_DIGESTS=$(docker image inspect --format '{{json .RepoDigests}}' "$IMAGE")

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
        -v "$EVIDENCE:/reproduction-evidence" \
        -w /work \
        "$IMAGE" python scripts/reproduce.py --evidence-dir /reproduction-evidence
}

if run_container; then
    status=0
else
    status=$?
fi
exit "$status"
