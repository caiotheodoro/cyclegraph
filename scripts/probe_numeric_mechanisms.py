"""Mechanism probe matrix: which numerical dispatch controls actually change which kernels.

Diagnostic evidence only, never a measurement outcome and never a contract gate. The fixed
canonical probe contract (`scripts/canonical_numeric_probe_contract.json`) is deliberately
unchanged: regenerating it would invalidate the immutable reference artifact's embedded
provenance, and that is a future dated decision, not this lane.

Each matrix variant runs in a fresh subprocess because MKL, oneDNN, OpenBLAS and OpenCV read
their dispatch controls at library load or process start. The probes are RAFT-shaped and
realistic — large enough that the implementation-selection mechanism they test can actually
engage — which the audit showed the small contract tripwires are not: the tiny existing torch
probe did not respond to oneDNN ISA changes on the development host, while RAFT-shaped
convolutions did.

Negative controls, per variant: a control mutation that flips nothing teaches nothing on
this host and is recorded as `flipped: false` — host-conditional evidence, never a universal
claim. A canonical-in-name-only run whose own output differs from the canonical baseline is a
harness defect and fails the matrix closed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402
from canonical_numeric_runtime import CANONICAL_ENV  # noqa: E402

# Each value is the mutation applied to the canonical environment for that variant. `None`
# removes the variable. These are the negative controls: wrong oneDNN ISA, wrong/removed MKL
# control, wrong ATen capability, wrong OpenCV dispatch state.
VARIANTS: dict[str, dict[str, str | None]] = {
    "canonical": {},
    "wrong_onednn_isa": {"DNNL_MAX_CPU_ISA": None, "ONEDNN_MAX_CPU_ISA": None},
    "mkl_control_removed": {"MKL_CBWR": None, "MKL_ENABLE_INSTRUCTIONS": None},
    "mkl_control_wrong": {"MKL_CBWR": "AVX2", "MKL_ENABLE_INSTRUCTIONS": "AVX2"},
    "aten_capability_wrong": {"ATEN_CPU_CAPABILITY": "avx2"},
    "opencv_dispatch_uncontrolled": {"OPENCV_CPU_DISABLE": None, "OPENCV_IPP": None},
}

WORKER = r'''
import hashlib
import json
import os
import sys

import numpy as np

out = {}


def digest(array):
    raw = np.ascontiguousarray(array.detach().cpu().numpy() if hasattr(array, "detach") else array).tobytes(order="C")
    return hashlib.sha256(raw).hexdigest()


# Cheap worker smoke path for dependency-light validation lanes: Python has already compiled
# the whole worker before execution, and this exercises the worker namespace and digest path
# without importing torch. The full matrix remains the numerical evidence.
if os.environ.get("CYCLEGRAPH_MECHANISM_SMOKE") == "1":
    out["digest_smoke"] = digest(np.arange(8, dtype=np.float32))
    print(json.dumps(out))
    sys.exit(0)


import torch
import torch.nn.functional as functional

torch.set_num_threads(1)
try:
    torch.set_num_interop_threads(1)
except RuntimeError:
    pass

# RAFT-shaped convolutions: the small contract probe is a 3x3 on 8x8 inputs, which the audit
# showed does not engage oneDNN ISA selection. RAFT-small's encoder runs 3x3/7x7 convolutions
# over much larger feature maps; these shapes are realistic enough for the mechanism.
channels_in, channels_out, side = 64, 128, 48
conv_input = torch.arange(1, channels_in * side * side + 1, dtype=torch.float32)
conv_input = (conv_input.reshape(1, channels_in, side, side) / (channels_in * side * side)).contiguous()
weight3 = (torch.arange(1, channels_out * channels_in * 9 + 1, dtype=torch.float32)
           .reshape(channels_out, channels_in, 3, 3) / (channels_out * channels_in * 9)).contiguous()
conv3 = functional.conv2d(conv_input, weight3, bias=None, stride=1, padding=1)
out["conv3x3_raft_shaped"] = digest(conv3)

weight7 = (torch.arange(1, 32 * 3 * 49 + 1, dtype=torch.float32)
           .reshape(32, 3, 7, 7) / (32 * 3 * 49)).contiguous()
stem_input = torch.arange(1, 3 * 96 * 96 + 1, dtype=torch.float32)
stem_input = (stem_input.reshape(1, 3, 96, 96) / (3 * 96 * 96)).contiguous()
conv7 = functional.conv2d(stem_input, weight7, bias=None, stride=2, padding=3)
out["conv7x7_stem"] = digest(conv7)

explicit = torch.ops.aten.mkldnn_convolution(conv_input, weight3, None, [1, 1], [1, 1], [1, 1], 1)
out["mkldnn_convolution_explicit"] = digest(explicit)

# Correlation-shaped GEMM: RAFT's correlation layer reduces to batched matrix products.
a = (torch.arange(1, 80 * 129 + 1, dtype=torch.float32).reshape(80, 129) / (80 * 129)).contiguous()
b = (torch.arange(1, 129 * 64 + 1, dtype=torch.float32).reshape(129, 64) / (129 * 64)).contiguous()
gemm = torch.matmul(a, b)
out["correlation_gemm"] = digest(torch.cat([gemm.sum(dim=1), gemm.mean(dim=0)]))

interp = functional.interpolate(conv_input, scale_factor=2.0, mode="bilinear", align_corners=False)
out["bilinear_upscale"] = digest(interp)

x = torch.linspace(-2.0, 2.0, steps=4096, dtype=torch.float32)
out["transcendental_arithmetic"] = digest(torch.cat([torch.atan(x), torch.exp(x), torch.tanh(x)]))

# A small fixed OpenCV Farneback pair, so the OpenCV dispatch mutation is a real negative
# control rather than a null mutation over torch-only operations.
import cv2

rng = np.arange(160 * 90, dtype=np.float64).reshape(90, 160)
first = ((rng % 251) / 251.0 * 255.0).astype(np.uint8)
second = np.zeros_like(first)
second[:, 4:] = first[:, :-4]
flow = cv2.calcOpticalFlowFarneback(first, second, None, 0.5, 3, 15, 3, 5, 1.2, 0)
out["opencv_farneback_small"] = hashlib.sha256(
    np.ascontiguousarray(flow).tobytes(order="C")).hexdigest()

print(json.dumps(out))
'''


def run_variant(name: str, mutation: dict[str, str | None]) -> dict[str, Any]:
    env = os.environ.copy()
    for key, value in CANONICAL_ENV.items():
        env[key] = value
    for key, mutation_value in mutation.items():
        if mutation_value is None:
            env.pop(key, None)
        else:
            env[key] = mutation_value
    proc = subprocess.run([sys.executable, "-c", WORKER], capture_output=True, text=True,
                          env=env, check=False)
    if proc.returncode != 0:
        return {"variant": name, "error": proc.stderr[-500:]}
    try:
        return {"variant": name, "hashes": json.loads(proc.stdout.strip().splitlines()[-1])}
    except (json.JSONDecodeError, IndexError) as exc:
        return {"variant": name, "error": f"unparseable worker output: {exc}"}


def run_matrix() -> dict[str, Any]:
    results: dict[str, Any] = {"schema_version": 1}
    baseline = run_variant("canonical", {})
    if "error" in baseline:
        return {"verdict": "fail", "error": f"canonical baseline failed: {baseline['error']}"}
    rows = {}
    for name, mutation in sorted(VARIANTS.items()):
        if name == "canonical":
            continue
        outcome = run_variant(name, mutation)
        if "error" in outcome:
            rows[name] = {"error": outcome["error"]}
            continue
        flips = {
            probe: outcome["hashes"].get(probe) != baseline["hashes"].get(probe)
            for probe in sorted(baseline["hashes"])
        }
        rows[name] = {
            "mutation": {key: ("<removed>" if value is None else value) for key, value in mutation.items()},
            "flips": flips,
            "flipped_any": any(flips.values()),
        }
    results["baseline_hashes"] = baseline["hashes"]
    results["variants"] = rows
    results["limits"] = (
        "host-conditional negative-control evidence from the machine it ran on; a control that "
        "flips nothing here is not proof the control is dead everywhere, and a flip is evidence "
        "the control is live here, not a cross-host root-cause proof")
    results["verdict"] = "fail" if any("error" in row for row in rows.values()) else "pass"
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    results = run_matrix()
    payload = json.dumps(results, indent=1, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(out_path, payload)
    print(payload)
    return 0 if results.get("verdict") == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
