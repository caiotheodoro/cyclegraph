#!/bin/sh
# Run the frozen held-out comparator inside the pinned numerical operating-system boundary.
# This script does not fetch assets, create the freeze tag, or decide licences; those are
# explicit preflight inputs. It writes only the single atomic outcome path through the
# results mount and is not part of offline validation.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
IMAGE_BASE=cyclegraph-reproduce
CACHE=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch

git_clean() {
  env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
    GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_GLOBAL=/dev/null git --no-replace-objects -c core.fsmonitor=false "$@"
}

mkdir -p "$CACHE"
if [ -L "$ROOT/results" ]; then
    echo "REFUSING: comparator results custody path is symbolic." >&2
    exit 2
fi
mkdir -p "$ROOT/results"
if [ ! -d "$ROOT/results" ] || [ -L "$ROOT/results" ]; then
    echo "REFUSING: comparator results custody path is not a regular directory." >&2
    exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: canonical comparator execution requires Docker." >&2
    exit 2
fi

HEAD_COMMIT=$(git_clean -C "$ROOT" rev-parse --verify 'HEAD^{commit}') || {
    echo "REFUSING: comparator launcher cannot resolve the exact HEAD commit." >&2
    exit 2
}
HARNESS_PARENT=$(mktemp -d "${TMPDIR:-/tmp}/cyclegraph-comparator-harness.XXXXXX")
HARNESS="$HARNESS_PARENT/repo"
cleanup() {
    if [ -n "${HARNESS_PARENT:-}" ] && [ -d "$HARNESS_PARENT" ]; then
        rm -rf "$HARNESS_PARENT"
    fi
}
trap cleanup EXIT

# The measurement never executes the mutable source checkout in place. Clone the exact HEAD
# into a fresh harness worktree, then audit every regular file against pinned commit blob
# identity. Ignored bytecode, extension modules, untracked source-tree payloads, mutable-index
# state and checkout attribute/filter state therefore cannot become harness code.
git_clean clone --no-local --no-checkout --quiet "$ROOT" "$HARNESS"
git_clean -C "$HARNESS" checkout --quiet --detach "$HEAD_COMMIT"
AUDIT_SCRIPT="$HARNESS_PARENT/audit_exact_worktree.py"
git_clean -C "$ROOT" cat-file blob "$HEAD_COMMIT:scripts/audit_exact_worktree.py" > "$AUDIT_SCRIPT" || {
    echo "REFUSING: exact audit helper is absent from the pinned HEAD commit." >&2
    exit 2
}
env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" python3 -I -S "$AUDIT_SCRIPT" "$HARNESS" "$HEAD_COMMIT"

# Build from the audited harness rather than the mutable launcher checkout. Image content is
# therefore governed by the same exact committed-byte boundary as the executed harness. The tag
# is unique to this invocation: a shared mutable tag can be overwritten by a concurrent build and
# even an immutable iidfile digest may then be absent from the local image store before `docker run`.
IMAGE="$IMAGE_BASE:canonical-cpu-v2-$(printf '%s' "$HEAD_COMMIT" | cut -c1-12)-$$"
IMAGE_ID_FILE="$HARNESS_PARENT/image.id"
docker build --iidfile "$IMAGE_ID_FILE" -f "$HARNESS/Dockerfile.reproduce" -t "$IMAGE" "$HARNESS"
IMAGE_ID=$(cat "$IMAGE_ID_FILE")
IMAGE_REPO_DIGESTS=$(docker image inspect --format '{{json .RepoDigests}}' "$IMAGE_ID")

run_container() {
    docker run --rm \
        --network none \
        --memory=20g --memory-swap=20g \
        --user "$(id -u):$(id -g)" \
        -e HOME=/tmp \
        -e TORCH_HOME=/torch-home \
        -e GIT_OPTIONAL_LOCKS=0 \
        -e PYTHONDONTWRITEBYTECODE=1 \
        -e CYCLEGRAPH_HELDOUT_RELEASE_ID \
        -e CYCLEGRAPH_HELDOUT_RELEASE_URL \
        -e CYCLEGRAPH_HELDOUT_RELEASE_CREATED_AT \
        -e CYCLEGRAPH_REPRO_IMAGE_ID="$IMAGE_ID" \
        -e CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS="$IMAGE_REPO_DIGESTS" \
        -v "$HARNESS:/work:ro" \
        "$@" \
        -v "$ROOT/results:/comparator-outcome" \
        -v "$CACHE:/torch-home:ro" \
        -w /work \
        "$IMAGE_ID" timeout --signal=TERM --kill-after=10s 12h python scripts/canonical_numeric_runtime.py python scripts/measure_flow_gain_prior_methods.py --out /comparator-outcome/flow_gain_prior_methods.json
}

set --
if [ -d "$ROOT/third_party" ] && [ ! -L "$ROOT/third_party" ]; then
    mkdir -p "$HARNESS/third_party"
    set -- "$@" -v "$ROOT/third_party:/work/third_party:ro"
fi

if run_container "$@"; then
    status=0
else
    status=$?
fi
exit "$status"
