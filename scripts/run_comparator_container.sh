#!/bin/sh
# Run the frozen held-out comparator inside the pinned numerical operating-system boundary.
# This script does not fetch assets, create the freeze tag, or decide licences; those are
# explicit preflight inputs. It writes only the single atomic outcome path through the
# results mount and is not part of offline validation.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
IMAGE=cyclegraph-reproduce:canonical-cpu-v2
CACHE=${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch

if ! command -v docker >/dev/null 2>&1; then
    echo "REFUSING: canonical comparator execution requires Docker." >&2
    exit 2
fi

mkdir -p "$CACHE" "$ROOT/results"
docker build -f "$ROOT/Dockerfile.reproduce" -t "$IMAGE" "$ROOT"

GIT_COMMON=$(env -i PATH="$PATH" HOME="$HOME" GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_GLOBAL=/dev/null git --no-replace-objects -c core.fsmonitor=false -C "$ROOT" rev-parse --git-common-dir)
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
    --memory=20g --memory-swap=20g \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    -e TORCH_HOME=/torch-home \
    -e GIT_OPTIONAL_LOCKS=0 \
    -e CYCLEGRAPH_HELDOUT_RELEASE_ID \
    -e CYCLEGRAPH_HELDOUT_RELEASE_URL \
    -e CYCLEGRAPH_HELDOUT_RELEASE_CREATED_AT \
    -v "$ROOT:/work:ro" \
    -v "$ROOT:$ROOT:ro" \
    $GIT_MOUNT_ARGS \
    -v "$ROOT/results:/work/results" \
    -v "$CACHE:/torch-home:ro" \
    -w /work \
    "$IMAGE" timeout --signal=TERM --kill-after=10s 12h python scripts/canonical_numeric_runtime.py python scripts/measure_flow_gain_prior_methods.py
