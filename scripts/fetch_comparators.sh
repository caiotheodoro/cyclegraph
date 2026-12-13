#!/usr/bin/env bash
# Fetch the external comparator implementations at the registered pins. Nothing is vendored
# into git: third_party/ is ignored because upstream licences and large weights are not this
# repository's to redistribute. This script fails closed until the owner/legal licence
# attestation envelope exists; it does not decide or resolve licence status.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
THIRD="$ROOT/third_party"
UNIMATCH_COMMIT="943a99006950ab6c84ea72a72beb147fdd03c19a"
COTRACKER_COMMIT="82e02e8029753ad4ef13cf06be7f4fc5facdda4d"
COTRACKER_HF_REVISION="bf55ea50d4390e1820a267f131cd6587240fb2c5"
GMFLOW_URL="https://s3.eu-central-1.amazonaws.com/avg-projects/unimatch/pretrained/gmflow-scale1-things-e9887eda.pth"
GMFLOW_SHA256="e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088"
COTRACKER_URL="https://huggingface.co/facebook/cotracker3/resolve/${COTRACKER_HF_REVISION}/scaled_offline.pth"
COTRACKER_SHA256="2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834"
RAFT_URL="https://download.pytorch.org/models/raft_small_C_T_V2-01064c6d.pth"
RAFT_SHA256="01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27"
TORCH_HOME_FETCH="${TORCH_HOME:-${XDG_CACHE_HOME:-"$HOME/.cache"}/cyclegraph/torch}"
ATTESTATION="$THIRD/licence-attestation.json"

git_clean() {
  (
    for variable in $(compgen -A variable GIT_); do
      unset "$variable"
    done
    GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null command git --no-replace-objects -c core.fsmonitor=false "$@"
  )
}

mkdir -p "$THIRD/unimatch" "$THIRD/cotracker" "$THIRD/checkpoints"   "$TORCH_HOME_FETCH/hub/checkpoints"
if [ ! -f "$ATTESTATION" ]; then
  cat >&2 <<MSG
REFUSING: $ATTESTATION is absent. CoTracker3 is CC-BY-NC-4.0 and the separately hosted
GMFlow checkpoint bytes carry no explicit licence grant known to this harness. The owner/legal
determination and attribution record must exist before fetching; this script does not resolve them.
MSG
  exit 2
fi
python3 - <<'PY' "$ROOT"
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from comparator_assets import licence_attestation
licence_attestation(Path(sys.argv[1]))
PY

# Never reuse an existing ignored upstream checkout: its local Git metadata is unauthenticated
# and ordinary fetch/checkout could execute mutable conversion or hook configuration.
rm -rf "$THIRD/unimatch"
git_clean clone --filter=blob:none https://github.com/autonomousvision/unimatch.git "$THIRD/unimatch"
git_clean -C "$THIRD/unimatch" fetch --depth 1 origin "$UNIMATCH_COMMIT"
git_clean -C "$THIRD/unimatch" checkout --detach "$UNIMATCH_COMMIT"
if [ "$(git_clean -C "$THIRD/unimatch" rev-parse HEAD)" != "$UNIMATCH_COMMIT" ]; then
  echo "REFUSING: UniMatch is not at the registered commit" >&2
  exit 1
fi

rm -rf "$THIRD/cotracker"
git_clean clone --filter=blob:none https://github.com/facebookresearch/co-tracker.git "$THIRD/cotracker"
git_clean -C "$THIRD/cotracker" fetch --depth 1 origin "$COTRACKER_COMMIT"
git_clean -C "$THIRD/cotracker" checkout --detach "$COTRACKER_COMMIT"
if [ "$(git_clean -C "$THIRD/cotracker" rev-parse HEAD)" != "$COTRACKER_COMMIT" ]; then
  echo "REFUSING: CoTracker is not at the registered commit" >&2
  exit 1
fi

fetch_hash() {
  url="$1" out="$2" expected="$3"
  if [ -L "$out" ]; then
    echo "REFUSING: $out is a symlink" >&2
    exit 1
  fi
  if [ ! -f "$out" ]; then
    curl -fL --retry 3 -o "$out.tmp" "$url"
    mv "$out.tmp" "$out"
  fi
  printf '%s  %s\n' "$expected" "$out" | sha256sum -c -
}

fetch_hash "$GMFLOW_URL" \
  "$THIRD/checkpoints/gmflow-scale1-things-e9887eda.pth" "$GMFLOW_SHA256"
fetch_hash "$COTRACKER_URL" \
  "$THIRD/checkpoints/cotracker3-scaled_offline-bf55ea50.pth" "$COTRACKER_SHA256"

cat <<MSG
UniMatch pinned at $UNIMATCH_COMMIT
CoTracker source pinned at $COTRACKER_COMMIT
CoTracker checkpoint pinned to Hugging Face revision $COTRACKER_HF_REVISION
GMFlow checkpoint sha256 verified: $GMFLOW_SHA256
CoTracker checkpoint sha256 verified: $COTRACKER_SHA256
RAFT-small is not downloaded here; the runner reuses only canonical cache bytes whose sha256 matches the registered pin.
Licence attestation envelope verified structurally; legal status remains an owner/legal determination.
MSG
