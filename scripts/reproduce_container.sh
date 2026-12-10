#!/bin/sh
# Build the pinned numerical operating-system boundary, then reproduce inside it.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
IMAGE=cyclegraph-reproduce:canonical-cpu-v2
CACHE=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch

if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: exact reproduction requires Docker for the pinned numerical OS boundary." >&2
    exit 2
fi

mkdir -p "$CACHE"
docker build -f "$ROOT/Dockerfile.reproduce" -t "$IMAGE" "$ROOT"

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
exec docker run --rm \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    -e TORCH_HOME=/torch-home \
    -e GIT_OPTIONAL_LOCKS=0 \
    -v "$ROOT:/work:ro" \
    $GIT_MOUNT_ARGS \
    -v "$CACHE:/torch-home" \
    -w /work \
    "$IMAGE" python scripts/reproduce.py
