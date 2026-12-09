#!/usr/bin/env bash
# Fetch the external comparator implementations at the registered pins. Nothing is vendored
# into git: third_party/ is ignored because upstream licences and large weights are not this
# repository's to redistribute.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
THIRD="$ROOT/third_party"
UNIMATCH_COMMIT="943a99006950ab6c84ea72a72beb147fdd03c19a"
COTRACKER_COMMIT="82e02e8029753ad4ef13cf06be7f4fc5facdda4d"
GMFLOW_URL="https://s3.eu-central-1.amazonaws.com/avg-projects/unimatch/pretrained/gmflow-scale1-things-e9887eda.pth"
GMFLOW_SHA256="e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088"

mkdir -p "$THIRD/unimatch" "$THIRD/checkpoints"
if [ ! -d "$THIRD/unimatch/.git" ]; then
  git clone --filter=blob:none https://github.com/autonomousvision/unimatch.git "$THIRD/unimatch"
fi
git -C "$THIRD/unimatch" fetch --depth 1 origin "$UNIMATCH_COMMIT"
git -C "$THIRD/unimatch" checkout --detach "$UNIMATCH_COMMIT"

checkpoint="$THIRD/checkpoints/gmflow-scale1-things-e9887eda.pth"
if [ ! -f "$checkpoint" ]; then
  curl -fL --retry 3 -o "$checkpoint.tmp" "$GMFLOW_URL"
  mv "$checkpoint.tmp" "$checkpoint"
fi
printf '%s  %s\n' "$GMFLOW_SHA256" "$checkpoint" | sha256sum -c -

cat <<MSG
UniMatch pinned at $UNIMATCH_COMMIT
CoTracker3 offline is loaded through torch.hub at facebookresearch/co-tracker@$COTRACKER_COMMIT
GMFlow checkpoint sha256 verified: $GMFLOW_SHA256
MSG
