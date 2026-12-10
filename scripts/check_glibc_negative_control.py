"""Host-conditional glibc negative control for the pinned reproduction container.

This is deliberately outside `make validate`: validation is container-free, while this check is
meaningful only inside the pinned linux/amd64 container on a host that actually has AVX/AVX2/FMA.
It demonstrates that the wrong tunable namespace leaves numerical libm output at the unmasked
high-ISA dispatch result, while the canonical mask matches the committed contract. It also
records an FMA-only mask as evidence that the FMA feature input is live; on this host the
resulting AVX implementation can agree bitwise with SSE2 on the exercised inputs, so that
equality is not treated as a false failure. A v2-only host cannot demonstrate the negative and
exits 77.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from canonical_numeric_probes import load_contract  # noqa: E402
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_ENV,
    canonical_container_mismatches,
    canonical_env_mismatches,
)

CHILD = r'''
import hashlib, json, sys
sys.path.insert(0, "scripts")
sys.path.insert(0, "src")
import canonical_numeric_probes as probes
scalar = probes._scalar_libm_probe()
entries = probes._numpy_ufunc_probes()
print(json.dumps({
    "scalar_libm": scalar["output_sha256"],
    "numpy_arctan_float64": entries["numpy_ufunc_arctan_float64"]["output_sha256"],
    "numpy_cos_float64": entries["numpy_ufunc_cos_float64"]["output_sha256"],
}))
'''


def _host_has_high_isa() -> bool:
    try:
        cpuinfo = Path("/proc/cpuinfo").read_text()
    except OSError:
        return False
    flags = next((line.split(":", 1)[1].split() for line in cpuinfo.splitlines()
                  if line.startswith("flags")), [])
    return all(feature in flags for feature in ("avx", "avx2", "fma"))


def _readback(tunables: str) -> dict[str, str]:
    env = os.environ.copy()
    env["GLIBC_TUNABLES"] = tunables
    result = subprocess.run(
        [sys.executable, "-c", CHILD], cwd=ROOT, env=env, check=True,
        capture_output=True, text=True)
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict):
        raise RuntimeError("negative-control child did not emit an object")
    return {str(key): str(value) for key, value in payload.items()}


def main() -> int:
    mismatches = canonical_container_mismatches()
    mismatches.extend(canonical_env_mismatches(os.environ))
    if mismatches:
        print(json.dumps({
            "status": "refused",
            "reason": "not the canonical pinned container/runtime",
            "mismatches": mismatches,
        }, indent=1))
        return 2
    if not _host_has_high_isa():
        print(json.dumps({
            "status": "skipped-host-conditional",
            "reason": "host lacks avx/avx2/fma, so high-ISA negative dispatch was never available",
        }, indent=1))
        return 77

    contract, contract_sha256 = load_contract(ROOT)
    probes = contract["probes"]
    canonical = _readback(CANONICAL_ENV["GLIBC_TUNABLES"])
    wrong_namespace = _readback(
        CANONICAL_ENV["GLIBC_TUNABLES"].replace("glibc.cpu.hwcaps", "glibc.tune.hwcaps", 1))
    fma_only = _readback("glibc.cpu.hwcaps=-FMA")
    without_fma_item = _readback(CANONICAL_ENV["GLIBC_TUNABLES"].replace("-FMA,", "", 1))
    expected = {
        "scalar_libm": probes["scalar_libm"]["output_sha256"],
        "numpy_arctan_float64": probes["numpy_ufunc_arctan_float64"]["output_sha256"],
        "numpy_cos_float64": probes["numpy_ufunc_cos_float64"]["output_sha256"],
    }
    negative_results = {
        "wrong_namespace_differs_from_canonical": any(
            wrong_namespace[name] != canonical[name] for name in expected),
        "fma_only_mask_differs_from_unmasked": any(
            fma_only[name] != wrong_namespace[name] for name in expected),
        "canonical_without_fma_item_differs_from_canonical": any(
            without_fma_item[name] != canonical[name] for name in expected),
    }
    # The last readback is evidence, not a pass condition: with AVX and AVX2 still masked,
    # removing the FMA item cannot reselect the FMA scalar implementation. On this host the
    # AVX and SSE2 scalar outputs also agree on the exercised probe inputs, so equality is an
    # honest dominance result rather than proof that the tunable is inert. The live negative is
    # the wrong namespace/default-dispatch comparison.
    status = ("pass" if canonical == expected
              and negative_results["wrong_namespace_differs_from_canonical"]
              and negative_results["fma_only_mask_differs_from_unmasked"] else "fail")
    print(json.dumps({
        "status": status,
        "host_conditional": True,
        "contract_sha256": contract_sha256,
        "canonical": canonical,
        "expected_contract": expected,
        "wrong_namespace": wrong_namespace,
        "fma_only_mask": fma_only,
        "canonical_without_fma_item": without_fma_item,
        "negative_results": negative_results,
    }, indent=1, sort_keys=True))
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
