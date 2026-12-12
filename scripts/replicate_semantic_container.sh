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

# Cheap host-side custody refusal before even a container build is spent. The in-container
# driver repeats the complete check and, more importantly, extracts immutable HEAD bytes; this
# preflight only avoids spending packaging work on a tree that cannot be reproduction input.
if ! git -C "$ROOT" diff --quiet HEAD -- >/dev/null 2>&1 || \
   ! git -C "$ROOT" diff --cached --quiet HEAD -- >/dev/null 2>&1; then
    echo "REFUSING: semantic replication requires the tracked source tree to equal HEAD exactly." >&2
    exit 2
fi
STATUS=$(git -C "$ROOT" status --porcelain=v1 --untracked-files=all 2>/dev/null) || {
    echo "REFUSING: git status failed; input custody cannot be audited." >&2
    exit 2
}
if [ -n "$STATUS" ]; then
    echo "REFUSING: semantic replication requires a clean non-ignored tree with no staged or untracked input." >&2
    exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: semantic replication requires Docker for the pinned numerical OS boundary." >&2
    exit 2
fi

mkdir -p "$CACHE" "$OUT"
docker build -f "$ROOT/Dockerfile.reproduce" -t "$IMAGE" "$ROOT"
IMAGE_ID=$(docker image inspect --format '{{.Id}}' "$IMAGE")
IMAGE_REPO_DIGESTS=$(docker image inspect --format '{{json .RepoDigests}}' "$IMAGE")

# A linked worktree's `.git` file points outside the mounted tree. Mount the common git
# directory at its unchanged absolute path in that case; an ordinary clone already carries
# its `.git` inside the root mount. Git is read-only (`GIT_OPTIONAL_LOCKS=0`) either way.
GIT_COMMON=$(git -C "$ROOT" rev-parse --git-common-dir)
case "$GIT_COMMON" in
    /*) ;;
    *) GIT_COMMON=$(CDPATH= cd -- "$ROOT/$GIT_COMMON" && pwd) ;;
esac
GIT_MOUNT_ARGS=
case "$GIT_COMMON" in
    "$ROOT"/*) ;;
    *) GIT_MOUNT_ARGS="-v $GIT_COMMON:$GIT_COMMON:ro" ;;
esac

# GIT_MOUNT_ARGS is exactly either empty or three shell words (-v source:target:ro).
# shellcheck disable=SC2086
echo "semantic replication evidence directory: $OUT" >&2
exec docker run --rm \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    -e TORCH_HOME=/torch-home \
    -e GIT_OPTIONAL_LOCKS=0 \
    -e CYCLEGRAPH_REPRO_IMAGE_ID="$IMAGE_ID" \
    -e CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS="$IMAGE_REPO_DIGESTS" \
    -v "$ROOT:/work:ro" \
    $GIT_MOUNT_ARGS \
    -v "$CACHE:/torch-home" \
    -v "$OUT:/out" \
    -w /work \
    "$IMAGE" python scripts/replicate_semantic.py --report-out /out/semantic_replication_report.json
