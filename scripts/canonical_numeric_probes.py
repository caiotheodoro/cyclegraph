"""Bitwise numerical probes for the canonical byte-reproduction boundary.

The probes are fail-closed tripwires, not a proof that every dependency dispatch mechanism is
controlled. They hash exact input and output bytes for fixed scalar libm, NumPy, projection,
rendering, OpenCV, torch and control-state cases. In the byte-reproduction/provenance lane any
mismatch refuses measurement before evidence is written. The separate semantic diagnostic lane
classifies only a well-formed output-hash mismatch as exact-bit provenance; fixed inputs, probe
membership, schemas, shapes, dtypes, byte lengths, runtime controls and probe crashes still fail
closed. Neither lane establishes anything about unexercised dispatch paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any, cast

import numpy as np
import numpy.typing as npt

from artifact_io import StrictJsonError, atomic_write_text, strict_json_loads_bytes
from canonical_numeric_runtime import (
    CANONICAL_CONTAINER,
    CANONICAL_ENV,
    CANONICAL_TORCH_THREADS,
)

ROOT = Path(__file__).resolve().parent.parent
# The reproduction image deliberately uninstalls its build-time project snapshot. Direct probe
# verification therefore resolves the tracked source tree exactly as the measurement script does.
sys.path.insert(0, str(ROOT / "src"))
CONTRACT_RELATIVE_PATH = "scripts/canonical_numeric_probe_contract.json"
CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256 = (
    "95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044")
CONTRACT_SCHEMA_VERSION = 1
INPUT_GENERATION_SCHEMA_VERSION = 1
CONTRACT_NAME = "cyclegraph-canonical-numeric-probes-v1"
CONTRACT_BIT_RULES = {
    "scalar": "concatenated little-endian IEEE-754 binary64 struct.pack('<d') values",
    "array": "exact C-order bytes of the contiguous output array; NaN payloads preserved",
    "comparison": "SHA256 plus exact byte length and metadata equality; never float equality",
    "endianness": "little-endian x86-64 linux/amd64 canonical boundary",
}
CONTRACT_LIMITS = [
    "tripwires over exercised paths only, not proof that all dependency dispatch is controlled",
    "raw CPUID in dependencies, unexercised dispatch paths, MXCSR transient mutation, "
    "CPU errata or emulation, and dependency behavior outside probe coverage remain residual",
    "the torch probe is not a full RAFT inference probe",
]
TORCH_PROBE_PREFIX = "torch_"

# The verifier-sensitive projection range recorded in round84 verification. These bounds are
# probe inputs only; they do not change any measurement geometry.
PROJECTION_RANGE_MIN = 0.00032939793880636163
PROJECTION_RANGE_MAX = 2.596779222656763


class ProbeContractError(RuntimeError):
    """The probe reference or an actual probe readback is not exact."""


def _sha256_parts(parts: list[bytes]) -> tuple[str, int]:
    digest = hashlib.sha256()
    length = 0
    for part in parts:
        digest.update(part)
        length += len(part)
    return digest.hexdigest(), length


def _f64_bytes(values: list[float] | tuple[float, ...]) -> bytes:
    return b"".join(struct.pack("<d", value) for value in values)


def _array_bytes(array: npt.NDArray[Any]) -> bytes:
    contiguous = np.ascontiguousarray(array)
    if not contiguous.flags.c_contiguous:
        raise ProbeContractError("probe output is not C-contiguous")
    return contiguous.tobytes(order="C")


def _array_descriptor(array: npt.NDArray[Any]) -> dict[str, object]:
    contiguous = np.ascontiguousarray(array)
    byteorder = contiguous.dtype.byteorder
    if byteorder == "=":
        endianness: str = sys.byteorder
    elif byteorder == "|":
        endianness = "not-applicable"
    else:
        endianness = {"<": "little", ">": "big"}.get(byteorder, byteorder)
    return {
        "dtype": str(contiguous.dtype),
        "shape": list(contiguous.shape),
        "endianness": endianness,
        "memory_order": "C",
        "nan_rule": "exact output bytes; NaN payload bits are preserved and never float-compared",
    }


def _spec_bytes(spec: dict[str, object]) -> bytes:
    return json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()


def _entry(
        *,
        input_parts: list[bytes],
        output_parts: list[bytes],
        input_schema: dict[str, object],
        output_descriptors: list[dict[str, object]]) -> dict[str, object]:
    input_sha256, input_bytes = _sha256_parts(input_parts)
    output_sha256, output_bytes = _sha256_parts(output_parts)
    return {
        "input_sha256": input_sha256,
        "input_bytes": input_bytes,
        "input_schema": input_schema,
        "output_sha256": output_sha256,
        "output_bytes": output_bytes,
        "output_descriptors": output_descriptors,
    }


def _scalar_descriptor(count: int) -> dict[str, object]:
    return {
        "dtype": "float64",
        "shape": [count],
        "endianness": "little",
        "memory_order": "packed-struct-<d",
        "nan_rule": "exact IEEE-754 bit patterns; NaN payload bits are preserved",
    }


def _scalar_libm_probe() -> dict[str, object]:
    # Ten thousand close inputs are deliberate: scalar libm implementation differences are
    # sparse one-ulp events, and a short endpoint-heavy sample can miss every one of them.
    sensitive = [0.1 + i * 1e-6 for i in range(10000)]
    projection = np.linspace(PROJECTION_RANGE_MIN, PROJECTION_RANGE_MAX, 64,
                             dtype=np.float64).tolist()
    values = sensitive + [float(value) for value in projection]
    other = [0.25 + (i % 17) * 0.03125 for i in range(len(values))]
    functions = ["sin", "cos", "tan", "atan", "atan2", "exp", "log", "sqrt", "expm1", "log2"]
    if hasattr(math, "fma"):
        functions.append("fma")
    outputs: list[float] = []
    for function in functions:
        for value, second in zip(values, other, strict=True):
            if function == "atan2":
                outputs.append(math.atan2(value, second))
            elif function == "fma":
                fma = getattr(math, "fma")
                outputs.append(float(fma(value, second, 0.125)))
            else:
                outputs.append(float(getattr(math, function)(value)))
    input_schema: dict[str, object] = {
        "sensitive_family": "0.1+i*1e-6 for i in range(10000)",
        "projection_range": [PROJECTION_RANGE_MIN, PROJECTION_RANGE_MAX],
        "projection_points": 64,
        "atan2_second_family": "0.25+(i%17)*0.03125",
        "functions": functions,
        "output_order": "function-major, then input order",
    }
    return _entry(
        input_parts=[_f64_bytes(values), _f64_bytes(other)],
        output_parts=[_f64_bytes(outputs)],
        input_schema=input_schema,
        output_descriptors=[_scalar_descriptor(len(outputs))],
    )


def _numpy_ufunc_probes() -> dict[str, dict[str, object]]:
    sensitive64 = 0.1 + np.arange(512, dtype=np.float64) * 1e-6
    projection64 = np.linspace(PROJECTION_RANGE_MIN, PROJECTION_RANGE_MAX, 512,
                               dtype=np.float64)
    x64 = np.concatenate([sensitive64, projection64]).astype("<f8", copy=False)
    y64 = (x64 * 0.5 + 0.125).astype("<f8", copy=False)
    x32 = x64.astype("<f4")
    y32 = y64.astype("<f4")
    unary = {
        "arctan": np.arctan,
        "tan": np.tan,
        "exp": np.exp,
        "log": np.log,
        "sin": np.sin,
        "cos": np.cos,
        "sqrt": np.sqrt,
    }
    entries: dict[str, dict[str, object]] = {}
    input_parts = [_array_bytes(x64), _array_bytes(y64), _array_bytes(x32), _array_bytes(y32)]
    for dtype_name, x, y in (("float64", x64, y64), ("float32", x32, y32)):
        for operation, function in unary.items():
            output = function(x)
            entries[f"numpy_ufunc_{operation}_{dtype_name}"] = _entry(
                input_parts=input_parts,
                output_parts=[_array_bytes(output)],
                input_schema={
                    "family": "512 sensitive points plus 512 projection-range points, concatenated",
                    "operation": operation,
                    "dtype": dtype_name,
                },
                output_descriptors=[_array_descriptor(output)],
            )
        hypot = np.hypot(x, y)
        entries[f"numpy_ufunc_hypot_{dtype_name}"] = _entry(
            input_parts=input_parts,
            output_parts=[_array_bytes(hypot)],
            input_schema={
                "family": "x and 0.5*x+0.125",
                "operation": "hypot",
                "dtype": dtype_name,
            },
            output_descriptors=[_array_descriptor(hypot)],
        )
    return entries


def _projection_entries() -> dict[str, dict[str, object]]:
    from cyclegraph.signal.gain import scaled_camera
    from cyclegraph.signal.synthetic import Scene, analytic_flow, hand_box_for, project, unproject

    cam = scaled_camera(960)
    points = np.array([
        [0.0, 0.0, 0.45],
        [0.05, -0.03, 0.45],
        [-0.11, 0.07, 0.80],
        [0.23, -0.19, 1.25],
        [-0.37, 0.29, 2.50],
        [0.61, 0.41, 2.50],
        [-0.02, 0.01, 0.45],
    ], dtype=np.float64)
    projected = project(cam, points)
    entries: dict[str, dict[str, object]] = {
        "projection_project_small": _entry(
            input_parts=[_array_bytes(points)],
            output_parts=[_array_bytes(projected)],
            input_schema={"camera": "scaled_camera(960)", "points_shape": [7, 3]},
            output_descriptors=[_array_descriptor(projected)],
        )
    }

    pixels = np.array([
        [cam.cx, cam.cy],
        [cam.cx + 10.25, cam.cy - 7.5],
        [cam.cx - 100.0, cam.cy + 40.0],
        [100.0, 100.0],
        [959.0, 539.0],
        [0.0, 0.0],
        [480.0, 270.0],
    ], dtype=np.float64)
    rays = unproject(cam, pixels)
    entries["projection_unproject_small"] = _entry(
        input_parts=[_array_bytes(pixels)],
        output_parts=[_array_bytes(rays)],
        input_schema={"camera": "scaled_camera(960)", "pixels_shape": [7, 2]},
        output_descriptors=[_array_descriptor(rays)],
    )

    translation = (0.02, 0.0, 0.0)
    scene = Scene(camera=cam, hand_box=hand_box_for(cam))
    flow = analytic_flow(scene, translation_m=translation)
    spec: dict[str, object] = {
        "camera": "scaled_camera(960)",
        "scene": "default hand and background distances",
        "translation_m": list(translation),
    }
    entries["projection_analytic_flow_960"] = _entry(
        input_parts=[_spec_bytes(spec)],
        output_parts=[_array_bytes(flow)],
        input_schema=spec,
        output_descriptors=[_array_descriptor(flow)],
    )
    return entries


def _rendered_pair() -> tuple[npt.NDArray[np.uint8], npt.NDArray[np.uint8], dict[str, object]]:
    from cyclegraph.signal.gain import scaled_camera
    from cyclegraph.signal.synthetic import Scene, hand_box_for, render_pair

    cam = scaled_camera(160)
    translation = (0.01, 0.0, 0.0)
    seed = 11
    scene = Scene(camera=cam, hand_box=hand_box_for(cam))
    first, second = render_pair(scene, translation_m=translation, seed=seed)
    spec = {
        "camera": "scaled_camera(160)",
        "scene": "default hand and background distances",
        "translation_m": list(translation),
        "seed": seed,
    }
    return first, second, spec


def _render_entry() -> dict[str, object]:
    first, second, spec = _rendered_pair()
    return _entry(
        input_parts=[_spec_bytes(spec)],
        output_parts=[_array_bytes(first), _array_bytes(second)],
        input_schema=spec,
        output_descriptors=[_array_descriptor(first), _array_descriptor(second)],
    )


def _opencv_flow_entry() -> dict[str, object]:
    from cyclegraph.signal.flow_farneback import FarnebackFlow

    first, second, render_spec = _rendered_pair()
    flow = FarnebackFlow().flow(first, second)
    if flow is None:
        raise ProbeContractError("OpenCV Farneback probe returned no finite nonzero flow")
    schema: dict[str, object] = {
        "render": render_spec,
        "farneback_parameters": {
            "pyr_scale": 0.5,
            "levels": 3,
            "winsize": 15,
            "iterations": 3,
            "poly_n": 5,
            "poly_sigma": 1.2,
        },
    }
    return _entry(
        input_parts=[_array_bytes(first), _array_bytes(second)],
        output_parts=[_array_bytes(flow)],
        input_schema=schema,
        output_descriptors=[_array_descriptor(flow)],
    )


def _f64_from_bits(bits: int) -> float:
    return float(struct.unpack("<d", bits.to_bytes(8, "little"))[0])


def _control_state_entry() -> dict[str, object]:
    smallest_subnormal = _f64_from_bits(1)
    normal_min = sys.float_info.min
    eps = 2.0 ** -52
    half_eps = eps * 0.5
    quarter_eps = eps * 0.25
    scalar_outputs = [
        smallest_subnormal * 1.0,
        normal_min * 0.5,
        normal_min * 0.25,
        (normal_min * 0.5) * 1.0,
        smallest_subnormal / 2.0,
        1.0 + half_eps,
        1.0 - quarter_eps,
        (1.0 + half_eps) - 1.0,
    ]
    bits32 = np.array([1, 2, 3, 0x007FFFFF], dtype=np.uint32)
    subnormals32 = bits32.view(np.float32)
    half32 = subnormals32 * np.float32(0.5)
    identity32 = subnormals32 * np.float32(1.0)
    divided32 = subnormals32 / np.float32(2.0)
    outputs32 = np.concatenate([half32, identity32, divided32]).astype(np.float32)
    input_schema: dict[str, object] = {
        "purpose": "behavioral detection of subnormal/rounding consequences; not control of MXCSR",
        "scalar_cases": [
            "smallest-subnormal*1", "normal-min*0.5", "normal-min*0.25",
            "(normal-min*0.5)*1", "smallest-subnormal/2", "1+eps/2", "1-eps/4",
            "(1+eps/2)-1",
        ],
        "float32_cases": ["bits*0.5", "bits*1.0", "bits/2.0"],
    }
    return _entry(
        input_parts=[
            _f64_bytes([smallest_subnormal, normal_min, eps, half_eps, quarter_eps]),
            _array_bytes(subnormals32),
        ],
        output_parts=[_f64_bytes(scalar_outputs), _array_bytes(outputs32)],
        input_schema=input_schema,
        output_descriptors=[
            _scalar_descriptor(len(scalar_outputs)),
            _array_descriptor(outputs32),
        ],
    )


def non_torch_probe_entries() -> dict[str, dict[str, object]]:
    entries = {"scalar_libm": _scalar_libm_probe()}
    entries.update(_numpy_ufunc_probes())
    entries.update(_projection_entries())
    entries["render_pair_160"] = _render_entry()
    entries["opencv_farneback_160"] = _opencv_flow_entry()
    entries["control_state_behavior"] = _control_state_entry()
    return entries


def _tensor_bytes(tensor: Any) -> bytes:
    return bytes(tensor.detach().contiguous().cpu().numpy().tobytes(order="C"))


def _tensor_descriptor(tensor: Any) -> dict[str, object]:
    array = tensor.detach().contiguous().cpu().numpy()
    return _array_descriptor(array)


def enforce_torch_probe_settings(torch: Any) -> None:
    """Enforce/read back torch's canonical execution settings exactly once as needed.

    PyTorch forbids a second `set_num_interop_threads` call even when the repeated value is
    identical. The RAFT loader therefore sets the value before calling the probe; the probe must
    treat an already-correct readback as enforced rather than re-calling the one-shot setter.
    """
    torch.set_num_threads(CANONICAL_TORCH_THREADS)
    if torch.get_num_interop_threads() != CANONICAL_TORCH_THREADS:
        try:
            torch.set_num_interop_threads(CANONICAL_TORCH_THREADS)
        except RuntimeError as exc:
            raise ProbeContractError(
                "torch interop threads cannot be set to the canonical value") from exc
    torch.use_deterministic_algorithms(True)
    capability = str(torch._C._get_cpu_capability())
    if (torch.get_num_threads() != CANONICAL_TORCH_THREADS
            or torch.get_num_interop_threads() != CANONICAL_TORCH_THREADS
            or not torch.are_deterministic_algorithms_enabled()
            or capability != "DEFAULT"):
        raise ProbeContractError(
            "torch numerical probes require the canonical torch CPU runtime; "
            f"threads={torch.get_num_threads()}/{torch.get_num_interop_threads()}, "
            f"deterministic={torch.are_deterministic_algorithms_enabled()}, "
            f"capability={capability!r}")


def _torch_probe_components(torch: Any) -> dict[str, Any]:
    """The fixed torch probe inputs and per-operation outputs, constructed once.

    The combined `torch_kernels` contract entry is unchanged; splitting the same fixed
    operations into named components is what lets a failure be attributed to the
    convolution, GEMM/reduction, interpolation or arithmetic class instead of one opaque
    combined hash.
    """
    import torch.nn.functional as functional

    conv_input = torch.arange(1, 193, dtype=torch.float32).reshape(1, 3, 8, 8) / 193.0
    conv_weight = (torch.arange(1, 55, dtype=torch.float32).reshape(2, 3, 3, 3)
                   / 55.0).contiguous()
    gemm_a = (torch.arange(1, 97, dtype=torch.float32).reshape(8, 12) / 97.0).contiguous()
    gemm_b = (torch.arange(1, 85, dtype=torch.float32).reshape(12, 7) / 85.0).contiguous()
    arithmetic_input = torch.linspace(-2.0, 2.0, steps=64, dtype=torch.float32)

    convolution = functional.conv2d(conv_input, conv_weight, bias=None, stride=1, padding=1)
    gemm = torch.matmul(gemm_a, gemm_b)
    reductions = torch.cat([
        gemm.sum(dim=1).reshape(-1),
        gemm.mean(dim=0).reshape(-1),
        gemm.max(dim=1).values.reshape(-1),
    ])
    interpolated = functional.interpolate(
        conv_input, size=(12, 12), mode="bilinear", align_corners=False)
    arithmetic = torch.cat([
        torch.atan(arithmetic_input),
        torch.exp(arithmetic_input),
        torch.tanh(arithmetic_input),
        arithmetic_input * arithmetic_input + arithmetic_input,
    ])
    return {
        "inputs": [conv_input, conv_weight, gemm_a, gemm_b, arithmetic_input],
        "components": {
            "convolution": convolution,
            "gemm_reduction": reductions,
            "interpolation": interpolated,
            "arithmetic": arithmetic,
        },
        "outputs": [convolution, reductions, interpolated, arithmetic],
    }


def torch_component_diagnostics(torch: Any) -> dict[str, object]:
    """Per-operation output hashes of the fixed torch probe, for failure attribution.

    Diagnostic provenance only: these are the same fixed operations the combined contract
    probe exercises, hashed per component so a cross-host mismatch names a failure class
    (convolution/GEMM-reduction/interpolation/arithmetic). They are not a contract gate and
    not a full RAFT inference probe.
    """
    probe = _torch_probe_components(torch)
    components = {}
    for name, tensor in sorted(probe["components"].items()):
        raw = _tensor_bytes(tensor)
        components[name] = {
            "output_sha256": hashlib.sha256(raw).hexdigest(),
            "output_bytes": len(raw),
        }
    return {
        "purpose": "per-component attribution of the fixed torch probe; diagnostic only, "
                   "not a full RAFT inference probe",
        "components": components,
    }


def torch_probe_entries(torch: Any) -> dict[str, dict[str, object]]:
    """Small fixed ATen/oneDNN tripwires; this is not a full RAFT inference probe."""
    enforce_torch_probe_settings(torch)

    probe = _torch_probe_components(torch)
    conv_input, conv_weight, gemm_a, gemm_b, arithmetic_input = probe["inputs"]
    convolution, reductions, interpolated, arithmetic = probe["outputs"]
    inputs = [conv_input, conv_weight, gemm_a, gemm_b, arithmetic_input]
    input_parts = [_tensor_bytes(tensor) for tensor in inputs]
    schema: dict[str, object] = {
        "construction": "fixed arange/linspace float32 tensors after canonical torch settings",
        "cases": [
            "conv2d 1x3x8x8 by 2x3x3x3 padding 1",
            "GEMM 8x12 times 12x7 plus sum/mean/max reductions",
            "bilinear interpolation to 12x12 align_corners=False",
            "atan/exp/tanh plus fused-source arithmetic expression over 64 points",
        ],
        "not_a_full_raft_inference_probe": True,
    }
    outputs = probe["outputs"]
    return {
        "torch_kernels": _entry(
            input_parts=input_parts,
            output_parts=[_tensor_bytes(tensor) for tensor in outputs],
            input_schema=schema,
            output_descriptors=[_tensor_descriptor(tensor) for tensor in outputs],
        )
    }


def exact_probe_json_equal(expected: object, actual: object) -> bool:
    """Iterative exact-type equality for JSON-shaped probe metadata.

    Python equality deliberately is not enough here: JSON booleans, integers and floats are
    distinct schema values even when `True == 1` or `1 == 1.0`. Pair memoization keeps shared
    acyclic metadata from exponential retraversal; cyclic input is simply not exact JSON.
    """
    if not probe_json_value_shape_valid(expected) or not probe_json_value_shape_valid(actual):
        return False
    pending: list[tuple[object, object]] = [(expected, actual)]
    compared_pairs: set[tuple[int, int]] = set()
    while pending:
        left, right = pending.pop()
        if type(left) is not type(right):
            return False
        if type(left) is dict:
            assert isinstance(right, dict)
            pair = (id(left), id(right))
            if pair in compared_pairs:
                continue
            compared_pairs.add(pair)
            if (set(left) != set(right)
                    or not all(type(key) is str for key in left)
                    or not all(type(key) is str for key in right)):
                return False
            pending.extend((left[key], right[key]) for key in left)
            continue
        if type(left) is list:
            assert isinstance(right, list)
            pair = (id(left), id(right))
            if pair in compared_pairs:
                continue
            compared_pairs.add(pair)
            if len(left) != len(right):
                return False
            pending.extend(zip(left, right, strict=True))
            continue
        if isinstance(left, float) and isinstance(right, float):
            if left != right:
                return False
            continue
        if left != right:
            return False
    return True


def probe_json_value_shape_valid(value: object, depth: int = 0) -> bool:
    """Whether an in-memory value is finite, acyclic, shallow JSON-shaped data.

    Object heights are memoized rather than occurrences being treated as shallow merely
    because a shared acyclic object was first seen near the root. Shared identity is not
    JSON data; its duplicated logical expansion must satisfy the same depth boundary.
    """
    active: set[int] = set()
    heights: dict[int, int] = {}
    stack: list[tuple[object, int, bool]] = [(value, depth, True)]
    while stack:
        current, current_depth, entering = stack.pop()
        if type(current) not in (dict, list):
            if current is None or type(current) in (str, bool):
                continue
            if type(current) is int:
                if abs(current) >= 10 ** 4300:
                    return False
                continue
            if type(current) is float and math.isfinite(current):
                continue
            return False
        marker = id(current)
        if not entering:
            active.remove(marker)
            if type(current) is dict:
                assert isinstance(current, dict)
                children = list(current.values())
            else:
                assert isinstance(current, list)
                children = list(current)
            child_heights = [heights.get(id(child), 0) for child in children
                             if type(child) in (dict, list)]
            height = max(child_heights, default=0) + (1 if child_heights else 0)
            heights[marker] = height
            if current_depth + height >= 64:
                return False
            continue
        if marker in active or current_depth >= 64:
            return False
        if marker in heights:
            continue
        if type(current) is dict and not all(type(key) is str for key in current):
            return False
        active.add(marker)
        stack.append((current, current_depth, False))
        if type(current) is dict:
            assert isinstance(current, dict)
            children = list(current.values())
        else:
            assert isinstance(current, list)
            children = list(current)
        stack.extend((child, current_depth + 1, True) for child in children)
    return True


def compare_probe_entry_differences(
        expected: dict[str, dict[str, object]],
        actual: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    """Structured exact-entry differences; absence, mutation and truncation are all present.

    The byte-reproduction lane treats every difference as fatal. The semantic diagnostic lane
    may proceed only when every difference is a well-formed `output_sha256` mismatch: shape,
    dtype, byte length, fixed input bytes and probe-set membership are still exact controls.
    """
    differences: list[dict[str, object]] = []
    for name in sorted(set(expected) - set(actual)):
        differences.append({"probe": name, "key": "entry", "expected": "present", "actual": "absent"})
    for name in sorted(set(actual) - set(expected)):
        differences.append({"probe": name, "key": "entry", "expected": "absent", "actual": "unexpected"})
    keys = (
        "input_sha256",
        "input_bytes",
        "input_schema",
        "output_sha256",
        "output_bytes",
        "output_descriptors",
    )
    for name in sorted(set(expected) & set(actual)):
        for key in keys:
            if not exact_probe_json_equal(expected[name].get(key), actual[name].get(key)):
                differences.append({
                    "probe": name,
                    "key": key,
                    "expected": expected[name].get(key),
                    "actual": actual[name].get(key),
                })
    return differences


def _probe_difference_message(difference: dict[str, object]) -> str:
    name = difference["probe"]
    key = difference["key"]
    if key == "entry" and difference["actual"] == "absent":
        return f"probe {name}: absent actual entry"
    if key == "entry" and difference["actual"] == "unexpected":
        return f"probe {name}: unexpected actual entry"
    return (f"probe {name}: {key} expected {difference['expected']!r}, "
            f"got {difference['actual']!r}")


def compare_probe_entries(
        expected: dict[str, dict[str, object]],
        actual: dict[str, dict[str, object]]) -> list[str]:
    """Exact entry comparison; absence, mutation and truncation are all failures."""
    return [_probe_difference_message(difference)
            for difference in compare_probe_entry_differences(expected, actual)]


def _sha256_hex(value: object) -> bool:
    return (type(value) is str and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


PROBE_ENTRY_KEYS = frozenset({
    "input_bytes",
    "input_schema",
    "input_sha256",
    "output_bytes",
    "output_descriptors",
    "output_sha256",
})
PROBE_OUTPUT_DESCRIPTOR_KEYS = frozenset({
    "dtype",
    "endianness",
    "memory_order",
    "nan_rule",
    "shape",
})
PROBE_OUTPUT_DTYPES = frozenset({"float32", "float64", "uint8"})
PROBE_OUTPUT_ENDIANNESS = frozenset({"little", "not-applicable"})
PROBE_OUTPUT_MEMORY_ORDERS = frozenset({"C", "packed-struct-<d"})
PROBE_OUTPUT_NAN_RULES = frozenset({
    "exact IEEE-754 bit patterns; NaN payload bits are preserved",
    "exact output bytes; NaN payload bits are preserved and never float-compared",
})


def probe_entry_shape_failures(
        entries: object, source: str = "probe contract") -> list[str]:
    """Typed closed shape validation for measurement-admission probe entries."""
    if type(entries) is not dict:
        return [f"{source} probe entries are not an object"]
    failures: list[str] = []
    for name, entry in entries.items():
        label = f"{source} probe entry {name!r}"
        if type(name) is not str or not name:
            failures.append(f"{source} probe entry name is absent or not a string")
            continue
        if (type(entry) is not dict
                or not all(type(key) is str for key in entry)
                or set(entry) != PROBE_ENTRY_KEYS):
            failures.append(f"{label} does not have the exact declared key set")
            continue
        for key in ("input_bytes", "output_bytes"):
            if type(entry[key]) is not int or entry[key] < 0:
                failures.append(f"{label} {key} is not a nonnegative integer")
        for key in ("input_sha256", "output_sha256"):
            if not _sha256_hex(entry[key]):
                failures.append(f"{label} {key} is not a sha256 hex digest")
        if type(entry["input_schema"]) is not dict:
            failures.append(f"{label} input_schema is not an object")
        elif not probe_json_value_shape_valid(entry["input_schema"]):
            failures.append(f"{label} input_schema is not finite acyclic JSON-shaped data")
        descriptors = entry["output_descriptors"]
        if type(descriptors) is not list or not descriptors:
            failures.append(f"{label} output_descriptors is not a nonempty list")
            continue
        for index, descriptor in enumerate(descriptors):
            descriptor_label = f"{label} output descriptor {index}"
            if (type(descriptor) is not dict
                    or not all(type(key) is str for key in descriptor)
                    or set(descriptor) != PROBE_OUTPUT_DESCRIPTOR_KEYS):
                failures.append(f"{descriptor_label} does not have the exact declared key set")
                continue
            for key in ("dtype", "endianness", "memory_order", "nan_rule"):
                if type(descriptor[key]) is not str or not descriptor[key]:
                    failures.append(f"{descriptor_label} {key} is not a nonempty string")
                    continue
                allowed = {
                    "dtype": PROBE_OUTPUT_DTYPES,
                    "endianness": PROBE_OUTPUT_ENDIANNESS,
                    "memory_order": PROBE_OUTPUT_MEMORY_ORDERS,
                    "nan_rule": PROBE_OUTPUT_NAN_RULES,
                }[key]
                if descriptor[key] not in allowed:
                    failures.append(f"{descriptor_label} {key} is outside the declared descriptor vocabulary")
            shape = descriptor["shape"]
            if (type(shape) is not list
                    or not all(type(dimension) is int and dimension >= 0 for dimension in shape)):
                failures.append(f"{descriptor_label} shape is not a nonnegative integer list")
    return failures


def split_probe_differences(
        differences: list[dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Split exact probe differences into (numerical-output-hash diagnostics, fatal controls).

    Only a well-formed `output_sha256` mismatch is diagnostic. A changed input hash, input
    length/schema, output byte length, dtype/shape descriptor, probe membership, malformed hash,
    or absent entry means this is not the fixed probe execution and fails before measurement.
    """
    diagnostic: list[dict[str, object]] = []
    fatal: list[dict[str, object]] = []
    for difference in differences:
        if (difference["key"] == "output_sha256"
                and _sha256_hex(difference["expected"])
                and _sha256_hex(difference["actual"])):
            diagnostic.append(difference)
        else:
            fatal.append(difference)
    return diagnostic, fatal


def contract_path(root: Path | None = None) -> Path:
    base = ROOT if root is None else root
    return base / CONTRACT_RELATIVE_PATH


def load_contract(root: Path | None = None) -> tuple[dict[str, Any], str]:
    path = contract_path(root)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ProbeContractError(f"canonical numerical probe contract cannot be read: {exc}") from exc
    try:
        contract = strict_json_loads_bytes(raw)
    except StrictJsonError as exc:
        raise ProbeContractError(f"canonical numerical probe contract cannot be parsed strictly: {exc}") from exc
    if not isinstance(contract, dict):
        raise ProbeContractError("canonical numerical probe contract is not a JSON object")
    contract_sha256 = hashlib.sha256(raw).hexdigest()
    if contract_sha256 != CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256:
        raise ProbeContractError(
            "canonical numerical probe contract hash is not the governed pinned bytes")
    return contract, contract_sha256


def _check_contract_static(contract: dict[str, Any]) -> None:
    expected_keys = {
        "bit_rules", "canonical_container", "contract_name", "glibc_tunables",
        "input_generation_schema_version", "limits", "probes", "schema_version",
    }
    mismatches: list[str] = []
    if set(contract) != expected_keys:
        mismatches.append("probe contract top-level keys are not the exact closed schema set")
    if type(contract.get("schema_version")) is not int or contract.get("schema_version") != CONTRACT_SCHEMA_VERSION:
        mismatches.append(
            f"probe contract schema_version expected {CONTRACT_SCHEMA_VERSION!r}, "
            f"got {contract.get('schema_version')!r}")
    if (type(contract.get("input_generation_schema_version")) is not int
            or contract.get("input_generation_schema_version") != INPUT_GENERATION_SCHEMA_VERSION):
        mismatches.append(
            f"probe contract input_generation_schema_version expected "
            f"{INPUT_GENERATION_SCHEMA_VERSION!r}, got "
            f"{contract.get('input_generation_schema_version')!r}")
    if contract.get("canonical_container") != CANONICAL_CONTAINER:
        mismatches.append(
            f"probe contract canonical_container expected {CANONICAL_CONTAINER!r}, "
            f"got {contract.get('canonical_container')!r}")
    if contract.get("glibc_tunables") != CANONICAL_ENV["GLIBC_TUNABLES"]:
        mismatches.append(
            f"probe contract glibc_tunables expected {CANONICAL_ENV['GLIBC_TUNABLES']!r}, "
            f"got {contract.get('glibc_tunables')!r}")
    if contract.get("contract_name") != CONTRACT_NAME:
        mismatches.append("probe contract contract_name is not the exact governed value")
    if contract.get("bit_rules") != CONTRACT_BIT_RULES:
        mismatches.append("probe contract bit_rules are not the exact governed object")
    if contract.get("limits") != CONTRACT_LIMITS:
        mismatches.append("probe contract limits are not the exact governed list")
    if not isinstance(contract.get("probes"), dict):
        mismatches.append("probe contract has no probes object")
    else:
        mismatches.extend(probe_entry_shape_failures(contract["probes"]))
    if mismatches:
        raise ProbeContractError("; ".join(mismatches))


def manifest_from_entries(
        entries: dict[str, dict[str, object]], contract_sha256: str) -> dict[str, object]:
    return {
        "contract_path": CONTRACT_RELATIVE_PATH,
        "contract_sha256": contract_sha256,
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "probes": entries,
    }


def expected_probe_manifest(root: Path | None = None, *, torch_only: bool = False) -> dict[str, object]:
    contract, contract_sha256 = load_contract(root)
    _check_contract_static(contract)
    probes = contract["probes"]
    if torch_only:
        entries = {name: value for name, value in probes.items() if name.startswith(TORCH_PROBE_PREFIX)}
    else:
        entries = {name: value for name, value in probes.items()
                   if not name.startswith(TORCH_PROBE_PREFIX)}
    if not entries:
        raise ProbeContractError("probe contract has no entries for the requested probe family")
    return manifest_from_entries(entries, contract_sha256)


def _expected_entries(contract: dict[str, Any], *, torch_only: bool) -> dict[str, dict[str, object]]:
    probes = contract["probes"]
    entries = {name: value for name, value in probes.items()
               if name.startswith(TORCH_PROBE_PREFIX) == torch_only}
    if not entries:
        raise ProbeContractError("probe contract has no entries for the requested probe family")
    return entries


def run_non_torch_probes(root: Path | None = None) -> dict[str, object]:
    """Run every non-torch probe and return the actual declared-shape readbacks."""
    contract, contract_sha256 = load_contract(root)
    _check_contract_static(contract)
    return manifest_from_entries(non_torch_probe_entries(), contract_sha256)


def _probe_entries_from_manifest(manifest: dict[str, object]) -> dict[str, dict[str, object]]:
    probes = manifest.get("probes")
    if not isinstance(probes, dict):
        raise ProbeContractError("actual probe manifest has no probes object")
    failures = probe_entry_shape_failures(probes, "actual probe manifest")
    if failures:
        raise ProbeContractError("; ".join(failures))
    return cast(dict[str, dict[str, object]], probes)


def diagnostic_non_torch_probes(
        root: Path | None = None) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Run probes for semantic replication: output-hash mismatch is diagnostic, controls fatal."""
    contract, _ = load_contract(root)
    _check_contract_static(contract)
    expected = _expected_entries(contract, torch_only=False)
    manifest = run_non_torch_probes(root)
    differences = compare_probe_entry_differences(expected, _probe_entries_from_manifest(manifest))
    diagnostic, fatal = split_probe_differences(differences)
    if fatal:
        raise ProbeContractError(
            "canonical numerical probe control mismatch: "
            + "; ".join(_probe_difference_message(difference) for difference in fatal))
    return manifest, diagnostic


def verify_non_torch_probes(root: Path | None = None) -> dict[str, object]:
    """Run and verify every non-torch probe, returning the exact declared readbacks."""
    contract, contract_sha256 = load_contract(root)
    _check_contract_static(contract)
    expected = _expected_entries(contract, torch_only=False)
    actual = non_torch_probe_entries()
    shape_failures = probe_entry_shape_failures(actual, "actual non-torch probe readback")
    if shape_failures:
        raise ProbeContractError("actual non-torch probe readback is malformed: "
                                 + "; ".join(shape_failures))
    failures = compare_probe_entries(expected, actual)
    if failures:
        raise ProbeContractError("canonical numerical probe mismatch: " + "; ".join(failures))
    return manifest_from_entries(actual, contract_sha256)


def run_torch_probes(torch: Any, root: Path | None = None) -> dict[str, object]:
    """Run the torch kernel probe after canonical settings and return actual readbacks."""
    contract, contract_sha256 = load_contract(root)
    _check_contract_static(contract)
    return manifest_from_entries(torch_probe_entries(torch), contract_sha256)


def diagnostic_torch_probes(
        torch: Any, root: Path | None = None) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Run torch probes for semantic replication under fail-closed control classification.

    A well-formed numerical output-hash mismatch is returned as exact-contract provenance. Every
    other difference is a control failure and raises before measurement.
    """
    contract, _ = load_contract(root)
    _check_contract_static(contract)
    expected = _expected_entries(contract, torch_only=True)
    manifest = run_torch_probes(torch, root)
    differences = compare_probe_entry_differences(expected, _probe_entries_from_manifest(manifest))
    diagnostic, fatal = split_probe_differences(differences)
    if fatal:
        raise ProbeContractError(
            "canonical torch numerical probe control mismatch: "
            + "; ".join(_probe_difference_message(difference) for difference in fatal))
    return manifest, diagnostic


def verify_torch_probes(torch: Any, root: Path | None = None) -> dict[str, object]:
    """Run and verify the torch kernel probe after torch's canonical settings are read back."""
    contract, contract_sha256 = load_contract(root)
    _check_contract_static(contract)
    expected = _expected_entries(contract, torch_only=True)
    actual = torch_probe_entries(torch)
    shape_failures = probe_entry_shape_failures(actual, "actual torch probe readback")
    if shape_failures:
        raise ProbeContractError("actual torch probe readback is malformed: "
                                 + "; ".join(shape_failures))
    failures = compare_probe_entries(expected, actual)
    if failures:
        raise ProbeContractError("canonical torch numerical probe mismatch: " + "; ".join(failures))
    return manifest_from_entries(actual, contract_sha256)


def generate_contract() -> dict[str, object]:
    entries = non_torch_probe_entries()
    try:
        import torch
    except ImportError as exc:
        raise ProbeContractError("contract generation requires the pinned torch runtime") from exc
    entries.update(torch_probe_entries(torch))
    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "contract_name": CONTRACT_NAME,
        "canonical_container": CANONICAL_CONTAINER,
        "glibc_tunables": CANONICAL_ENV["GLIBC_TUNABLES"],
        "input_generation_schema_version": INPUT_GENERATION_SCHEMA_VERSION,
        "bit_rules": dict(CONTRACT_BIT_RULES),
        "limits": list(CONTRACT_LIMITS),
        "probes": entries,
    }


def write_contract(path: Path) -> None:
    payload = json.dumps(generate_contract(), indent=1, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="generate the probe contract")
    parser.add_argument("--out", default=str(contract_path()))
    args = parser.parse_args(argv)
    if args.write:
        write_contract(Path(args.out))
        print(f"wrote {args.out}")
        return 0
    verify_non_torch_probes(ROOT)
    print("canonical numerical probes match the contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
