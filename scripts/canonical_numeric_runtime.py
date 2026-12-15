"""Canonical numerical runtime for byte-reproduced CPU measurement artifacts.

The measured floating-point kernels dispatch by CPU feature, implementation library,
parallel runtime, and operating-system math library. Byte reproduction therefore needs a
fixed operating-system boundary plus an enumerated low-ISA execution boundary, not merely
fixed package versions. These values are process inputs because OpenCV, oneDNN, NumPy,
OpenBLAS, and glibc read their dispatch controls at library load or process startup. The
container marker is part of the contract: it pins the Python/glibc/libm implementation whose
transcendental and hypotenuse functions the pinned wheels dynamically use. The glibc mask
constrains scalar double-precision transcendentals to SSE2 while low vector libm remains the
x86-64-v2 low-ISA boundary; neither this module nor the probe gate claims to control raw CPUID
use in every dependency, unexercised dispatch paths, MXCSR state, or CPU errata.
"""

from __future__ import annotations

import os
import platform
import sys
from collections.abc import Mapping
from pathlib import Path

from artifact_io import StrictJsonError, strict_json_loads_file

CANONICAL_ENV = {
    # glibc 2.36 reads this exact negative-mask namespace before libm/libmvec IFUNC
    # resolution. It constrains scalar double-precision transcendentals to their SSE2
    # implementations on x86-64-v2 hosts; low vector libm selection remains the x86-64-v2
    # low-ISA boundary (SSE4.1 for the `_ZGVb` symbols). SSE4.1 is deliberately not masked
    # because it is part of that accepted floor. `MathVec_Prefer_No_AVX512` is a real libmvec preference input,
    # but it is dominated here because both AVX512F and AVX512DQ are masked. This tunable does
    # not hide raw CPUID from dependencies or control MXCSR state, CPU errata, or unexercised
    # dependency dispatch paths.
    "GLIBC_TUNABLES": (
        "glibc.cpu.hwcaps="
        "-AVX,-AVX2,-FMA,-FMA4,"
        "-AVX512F,-AVX512CD,-AVX512BW,-AVX512DQ,"
        "-AVX512ER,-AVX512PF,-AVX512VL"
    ),
    "OPENCV_CPU_DISABLE": (
        "SSE4.1,SSE4.2,AVX,FP16,AVX2,AVX_VNNI,AVX512-SKX,AVX512-CLX"
    ),
    "OPENCV_IPP": "disabled",
    "DNNL_MAX_CPU_ISA": "SSE41",
    "ATEN_CPU_CAPABILITY": "default",
    "NPY_DISABLE_CPU_FEATURES": "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "MKL_CBWR": "SSE4_2",
    "MKL_ENABLE_INSTRUCTIONS": "SSE4_2",
    "OPENBLAS_NUM_THREADS": "1",
    "OPENBLAS_CORETYPE": "NEHALEM",
    "NUMEXPR_NUM_THREADS": "1",
    "OPENCV_NUM_THREADS": "1",
    # Hash randomization is not a numerical kernel, but it is still a process-level
    # byte-reproduction input whenever any implementation detail iterates an unordered
    # collection. Fix it rather than audit every dependency forever.
    "PYTHONHASHSEED": "0",
}
CANONICAL_CONTRACT = "cyclegraph-canonical-cpu-v2"
CANONICAL_OPENCV_THREADS = 1
CANONICAL_TORCH_THREADS = 1
CANONICAL_CONTAINER = {
    "image": (
        "python:3.11.18-slim-bookworm@"
        "sha256:0f6686ddd2ccdb042d2b5b15f1cc6f015b2fdf5dc159fcccd9d4ad9d70904898"
    ),
    "platform": "linux/amd64",
    "python": "3.11.18",
    "glibc": "2.36",
}
CANONICAL_CONTAINER_FILE = Path("/etc/cyclegraph-canonical-container.json")
CANONICAL_CPU_BASELINE = "x86-64-v2"
# Linux names SSE3 `pni`. The rest are the x86-64-v2 feature flags relevant to
# the fixed NumPy/OpenBLAS/OpenCV kernel boundary.
CANONICAL_CPU_FLAGS = ("pni", "ssse3", "sse4_1", "sse4_2", "popcnt", "cx16", "lahf_lm")


def canonical_cpu_mismatches(cpuinfo: str | None = None) -> list[str]:
    """Reasons the host cannot execute the declared x86-64-v2 numerical baseline."""
    if cpuinfo is None:
        try:
            cpuinfo = Path("/proc/cpuinfo").read_text()
        except OSError as exc:
            return [f"/proc/cpuinfo cannot be read for the x86-64-v2 baseline check: {exc}"]
    entries: list[tuple[str, set[str]]] = []
    processor = "unknown"
    for line in cpuinfo.splitlines():
        if line.startswith("processor"):
            processor = line.split(":", 1)[1].strip()
        elif line.startswith("flags"):
            entries.append((processor, set(line.split(":", 1)[1].split())))
    if not entries:
        return ["/proc/cpuinfo has no flags entry for the x86-64-v2 baseline check"]
    failures = []
    for cpu, flags in entries:
        missing = [name for name in CANONICAL_CPU_FLAGS if name not in flags]
        if missing:
            failures.append(f"cpu{cpu} lacks {','.join(missing)}")
    if failures:
        return ["CPU lacks x86-64-v2 baseline feature(s): " + "; ".join(failures)]
    return []


# Measurement children are closed-world: only these operational variables may pass through
# the parent process. Everything else is dropped before execution, so variables such as
# LD_PRELOAD, PYTHONPATH, compiler flags, credential-bearing variables, or ad-hoc dependency
# overrides cannot become unrecorded numerical inputs. PYTHONPATH is not admitted here; the
# reproduction drivers set it explicitly to the audited isolated source extraction.
CANONICAL_CUSTODY_ENV = {
    "PYTHONNOUSERSITE": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
}

CANONICAL_PASSTHROUGH_ENV_KEYS = frozenset({
    "PATH",
    "HOME",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TORCH_HOME",
    "XDG_CACHE_HOME",
    "GIT_OPTIONAL_LOCKS",
    "GIT_NO_REPLACE_OBJECTS",
    "CYCLEGRAPH_HELDOUT_RELEASE_ID",
    "CYCLEGRAPH_HELDOUT_RELEASE_URL",
    "CYCLEGRAPH_HELDOUT_RELEASE_CREATED_AT",
})


def canonical_subprocess_env(parent: Mapping[str, str] | None = None) -> dict[str, str]:
    """A closed-world canonical measurement environment.

    The canonical numerical controls dominate any colliding parent value. Non-allowlisted
    parent variables are dropped rather than propagated and merely documented later.
    """
    source = os.environ if parent is None else parent
    env = {key: source[key] for key in sorted(CANONICAL_PASSTHROUGH_ENV_KEYS) if key in source}
    env.update(CANONICAL_ENV)
    # Import-path hygiene is fixed rather than inherited. These are custody controls, not
    # numerical-contract variables, so they do not alter the registered CANONICAL_ENV artifact.
    env.update(CANONICAL_CUSTODY_ENV)
    return env


def canonical_environment_admission(environ: Mapping[str, str] | None = None) -> dict[str, object]:
    """Secret-free evidence about how the parent environment was admitted.

    Key names can themselves be operator-chosen, so non-admitted names are represented only
    by digests. Admitted values are never copied into evidence; their digests and lengths are
    enough to detect a changed operational input without publishing paths or accidental secrets.
    """
    import hashlib

    source = os.environ if environ is None else environ
    admitted = {
        key: {
            "value_sha256": hashlib.sha256(source[key].encode("utf-8", "surrogateescape")).hexdigest(),
            "value_bytes": len(source[key].encode("utf-8", "surrogateescape")),
        }
        for key in sorted(CANONICAL_PASSTHROUGH_ENV_KEYS)
        if key in source
    }
    dropped = sorted(
        hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()
        for key in source
        if key not in CANONICAL_PASSTHROUGH_ENV_KEYS
        and key not in CANONICAL_ENV
        and key not in CANONICAL_CUSTODY_ENV
    )
    return {
        "closed_world": True,
        "admitted_passthrough_keys": sorted(admitted),
        "admitted_passthrough_values": admitted,
        "canonical_control_keys": sorted(CANONICAL_ENV),
        "fixed_custody_control_keys": sorted(CANONICAL_CUSTODY_ENV),
        "dropped_parent_key_count": len(dropped),
        "dropped_parent_key_sha256": dropped,
        "unexpected_variables_propagated": False,
        "values_recorded": False,
    }


def canonical_env_mismatches(environ: Mapping[str, str]) -> list[str]:
    return [
        f"{name}={environ.get(name)!r}, required {required!r}"
        for name, required in CANONICAL_ENV.items()
        if environ.get(name) != required
    ]


def canonical_container_runtime_corroboration() -> dict[str, object]:
    """Independent runtime facts that corroborate the self-attested container marker.

    The base-image digest itself cannot be proven from inside the container; that residual is
    explicit. Python, glibc, operating system and machine architecture can be measured rather
    than trusted from the marker literal.
    """
    try:
        libc_text = os.confstr("CS_GNU_LIBC_VERSION")
    except (AttributeError, OSError, ValueError):
        libc_text = ""
    libc_version = ""
    parts = (libc_text or "").split()
    if len(parts) >= 2 and parts[0] == "glibc":
        libc_version = parts[1]
    actual = {
        "python": platform.python_version(),
        "glibc": libc_version or "absent",
        "system": platform.system(),
        "machine": platform.machine(),
    }
    mismatches: list[str] = []
    if actual["python"] != CANONICAL_CONTAINER["python"]:
        mismatches.append(
            f"runtime python={actual['python']!r}, required {CANONICAL_CONTAINER['python']!r}")
    if actual["glibc"] != CANONICAL_CONTAINER["glibc"]:
        mismatches.append(
            f"runtime glibc={actual['glibc']!r}, required {CANONICAL_CONTAINER['glibc']!r}")
    if actual["system"] != "Linux":
        mismatches.append(f"runtime system={actual['system']!r}, required 'Linux'")
    if actual["machine"] not in ("x86_64", "AMD64"):
        mismatches.append(f"runtime machine={actual['machine']!r}, required linux/amd64-compatible x86_64")
    return {
        **actual,
        "mismatches": mismatches,
        "corroborated_fields": ["python", "glibc", "system", "machine"],
        "self_attested_residual_fields": ["image", "platform"],
        "base_image_digest_independently_proven_inside_container": False,
    }


def canonical_container_mismatches(path: Path | None = None) -> list[str]:
    """Reasons the running container is not the exact numerical OS boundary.

    The marker exactness check is necessary but not sufficient: a static literal can be copied
    into the wrong image. Runtime Python/glibc/system/machine facts are therefore measured as
    far as the container can measure them. The base-image digest remains self-attested inside
    the container and is corroborated only by wrapper-supplied image identity evidence.
    """
    marker = CANONICAL_CONTAINER_FILE if path is None else path
    try:
        actual = strict_json_loads_file(marker)
    except StrictJsonError as exc:
        return [f"canonical container marker {marker} cannot be parsed strictly: {exc}"]
    if not isinstance(actual, dict):
        return [f"canonical container marker {marker} is not a JSON object"]
    expected_keys = set(CANONICAL_CONTAINER)
    actual_keys = set(actual)
    if actual_keys != expected_keys:
        return [
            f"canonical container marker keys are {sorted(actual_keys)!r}, "
            f"required exactly {sorted(expected_keys)!r}"
        ]
    mismatches = [
        f"container {name}={actual.get(name)!r}, required {required!r}"
        for name, required in CANONICAL_CONTAINER.items()
        if actual.get(name) != required
    ]
    corroboration = canonical_container_runtime_corroboration()
    runtime_mismatches = corroboration.get("mismatches")
    if isinstance(runtime_mismatches, list):
        mismatches.extend(str(item) for item in runtime_mismatches)
    return mismatches


def provenance(environ: Mapping[str, str]) -> dict[str, object]:
    return {
        "contract": CANONICAL_CONTRACT,
        **{name.lower(): environ[name] for name in CANONICAL_ENV},
        "opencv_num_threads": CANONICAL_OPENCV_THREADS,
        "cpu_baseline": CANONICAL_CPU_BASELINE,
        "container": CANONICAL_CONTAINER,
    }


def main(argv: list[str] | None = None) -> int:
    """Exec a command under the canonical numeric environment."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: canonical_numeric_runtime.py COMMAND [ARG ...]", file=sys.stderr)
        return 2
    os.execvpe(args[0], args, canonical_subprocess_env())
    return 127  # pragma: no cover - execvpe either replaces the process or raises


if __name__ == "__main__":
    raise SystemExit(main())
