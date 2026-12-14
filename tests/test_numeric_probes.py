"""Focused structural tests for the canonical numerical-probe contract."""

from __future__ import annotations

import hashlib
import typing
import copy
import json
import re
import shutil
import struct
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import canonical_numeric_probes as probes  # noqa: E402
import reproduce  # noqa: E402
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_ENV,
    canonical_container_mismatches,
    canonical_env_mismatches,
    canonical_environment_admission,
    canonical_subprocess_env,
)

EXACT_GLIBC_TUNABLES = (
    "glibc.cpu.hwcaps="
    "-AVX,-AVX2,-FMA,-FMA4,"
    "-AVX512F,-AVX512CD,-AVX512BW,-AVX512DQ,"
    "-AVX512ER,-AVX512PF,-AVX512VL"
)


def test_glibc_tunables_exact_spelling_namespace_order_and_punctuation() -> None:
    assert CANONICAL_ENV["GLIBC_TUNABLES"] == EXACT_GLIBC_TUNABLES
    assert "glibc.tune.hwcaps" not in CANONICAL_ENV["GLIBC_TUNABLES"]
    assert "SSE4_1" not in CANONICAL_ENV["GLIBC_TUNABLES"]


def test_container_boundary_carries_the_same_glibc_tunables_literal() -> None:
    dockerfile = (ROOT / "Dockerfile.reproduce").read_text()
    match = re.search(r"^ENV GLIBC_TUNABLES=(\S+)$", dockerfile, re.M)
    assert match is not None
    assert match.group(1) == CANONICAL_ENV["GLIBC_TUNABLES"]


def test_canonical_subprocess_env_reaches_process_initial_environment() -> None:
    child = subprocess.run(
        [sys.executable, "-c", "import os; print(os.environ.get('GLIBC_TUNABLES', ''))"],
        env=canonical_subprocess_env(), check=True, capture_output=True, text=True)
    assert child.stdout.strip() == EXACT_GLIBC_TUNABLES


def test_canonical_subprocess_env_is_closed_world_and_admission_is_secret_free() -> None:
    parent = {
        "PATH": "/pinned-bin",
        "LD_PRELOAD": "/hostile.so",
        "PYTHONPATH": "/hostile-python",
        "CYCLEGRAPH_HELDOUT_RELEASE_ID": "release-synthetic",
        "SECRET_TOKEN": "do-not-propagate",
    }
    env = canonical_subprocess_env(parent)
    assert env["PATH"] == "/pinned-bin"
    assert env["CYCLEGRAPH_HELDOUT_RELEASE_ID"] == "release-synthetic"
    assert "LD_PRELOAD" not in env
    assert "PYTHONPATH" not in env
    assert "SECRET_TOKEN" not in env
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["PYTHONDONTWRITEBYTECODE"] == "1"
    admission = canonical_environment_admission(parent)
    assert admission["closed_world"] is True
    assert admission["unexpected_variables_propagated"] is False
    admitted_keys = admission["admitted_passthrough_keys"]
    assert isinstance(admitted_keys, list)
    assert "SECRET_TOKEN" not in admitted_keys
    assert admission["dropped_parent_key_count"] == 3
    assert "do-not-propagate" not in str(admission)


class _FakeTorchCapability:
    @staticmethod
    def _get_cpu_capability() -> str:
        return "DEFAULT"


class _FakeTorch:
    def __init__(self, interop_threads: int, *, fail_interop_set: bool = False) -> None:
        self.threads = 8
        self.interop_threads = interop_threads
        self.fail_interop_set = fail_interop_set
        self.interop_set_calls = 0
        self.deterministic = False
        self._C = _FakeTorchCapability()

    def set_num_threads(self, value: int) -> None:
        self.threads = value

    def get_num_threads(self) -> int:
        return self.threads

    def set_num_interop_threads(self, value: int) -> None:
        self.interop_set_calls += 1
        if self.fail_interop_set:
            raise RuntimeError("already set")
        self.interop_threads = value

    def get_num_interop_threads(self) -> int:
        return self.interop_threads

    def use_deterministic_algorithms(self, value: bool) -> None:
        self.deterministic = value

    def are_deterministic_algorithms_enabled(self) -> bool:
        return self.deterministic


def test_torch_probe_settings_do_not_recall_one_shot_interop_setter() -> None:
    fake = _FakeTorch(interop_threads=1, fail_interop_set=True)
    probes.enforce_torch_probe_settings(fake)
    assert fake.interop_set_calls == 0
    assert fake.threads == 1
    assert fake.deterministic


def test_torch_probe_settings_fail_closed_when_interop_cannot_be_corrected() -> None:
    fake = _FakeTorch(interop_threads=2, fail_interop_set=True)
    with pytest.raises(probes.ProbeContractError, match="interop threads"):
        probes.enforce_torch_probe_settings(fake)


def test_canonical_env_glibc_negative_controls() -> None:
    missing = dict(CANONICAL_ENV)
    del missing["GLIBC_TUNABLES"]
    assert canonical_env_mismatches(missing)

    wrong_namespace = dict(CANONICAL_ENV)
    wrong_namespace["GLIBC_TUNABLES"] = EXACT_GLIBC_TUNABLES.replace(
        "glibc.cpu.hwcaps", "glibc.tune.hwcaps", 1)
    assert canonical_env_mismatches(wrong_namespace)

    wrong_spelling = dict(CANONICAL_ENV)
    wrong_spelling["GLIBC_TUNABLES"] = EXACT_GLIBC_TUNABLES.replace("-FMA4", "-fma4", 1)
    assert canonical_env_mismatches(wrong_spelling)

    wrong_order = dict(CANONICAL_ENV)
    wrong_order["GLIBC_TUNABLES"] = EXACT_GLIBC_TUNABLES.replace("-AVX,-AVX2", "-AVX2,-AVX", 1)
    assert canonical_env_mismatches(wrong_order)


def _entry(payload: bytes, *, output_bytes: int | None = None) -> dict[str, object]:
    digest = hashlib.sha256(payload).hexdigest()
    return {
        "input_sha256": digest,
        "input_bytes": len(payload),
        "input_schema": {"case": "synthetic-negative-control"},
        "output_sha256": digest,
        "output_bytes": len(payload) if output_bytes is None else output_bytes,
        "output_descriptors": [{"dtype": "uint8", "shape": [len(payload)], "endianness": "not-applicable"}],
    }


def test_probe_input_schema_comparison_uses_exact_json_types() -> None:
    contract, _ = probes.load_contract(ROOT)
    probes._check_contract_static(contract)
    expected = {
        name: value for name, value in contract["probes"].items()
        if not name.startswith(probes.TORCH_PROBE_PREFIX)
    }
    name = next(iter(expected))
    schema = expected[name]["input_schema"]
    assert isinstance(schema, dict)

    def with_scalar(value: object) -> tuple[dict[str, Any], dict[str, Any]]:
        actual = json.loads(json.dumps(expected))
        actual[name]["input_schema"] = {"probe_scalar": value}
        expected_schema = {"probe_scalar": True if value != 0 else False}
        expected_copy = json.loads(json.dumps(expected))
        expected_copy[name]["input_schema"] = expected_schema
        return actual, expected_copy

    for confused in (1, 1.0):
        actual, expected_copy = with_scalar(confused)
        assert probes.compare_probe_entry_differences(expected_copy, actual)

    bool_actual, bool_expected = with_scalar(True)
    assert probes.compare_probe_entry_differences(bool_expected, bool_actual) == []


def test_probe_comparison_detects_bit_mutation_truncation_and_absent_key() -> None:
    expected = {"probe": _entry(b"abcdef")}
    assert probes.compare_probe_entries(expected, {"probe": _entry(b"abcdef")}) == []

    mutated = {"probe": _entry(bytes([ord("a") ^ 1]) + b"bcdef")}
    assert any("output_sha256" in failure
               for failure in probes.compare_probe_entries(expected, mutated))

    truncated = {"probe": _entry(b"abcdef", output_bytes=5)}
    assert any("output_bytes" in failure
               for failure in probes.compare_probe_entries(expected, truncated))

    assert any("absent actual entry" in failure
               for failure in probes.compare_probe_entries(expected, {}))

    missing_field = {"probe": {key: value for key, value in expected["probe"].items()
                               if key != "output_sha256"}}
    assert any("output_sha256" in failure
               for failure in probes.compare_probe_entries(expected, missing_field))


def test_probe_nan_payloads_are_bitwise_not_float_equal() -> None:
    nan_a = struct.pack("<Q", 0x7FF8000000000001)
    nan_b = struct.pack("<Q", 0x7FF8000000000002)
    assert nan_a != nan_b
    assert hashlib.sha256(nan_a).hexdigest() != hashlib.sha256(nan_b).hexdigest()
    same = {"nan_probe": _entry(nan_a)}
    assert probes.compare_probe_entries(same, {"nan_probe": _entry(nan_a)}) == []
    assert probes.compare_probe_entries(same, {"nan_probe": _entry(nan_b)})


def test_wrong_probe_declaration_in_protected_artifact_refuses(tmp_path: Path) -> None:
    contract_source = ROOT / probes.CONTRACT_RELATIVE_PATH
    contract_target = tmp_path / probes.CONTRACT_RELATIVE_PATH
    contract_target.parent.mkdir(parents=True)
    shutil.copyfile(contract_source, contract_target)
    current = json.loads((ROOT / "results/flow_gain_seeds.json").read_text())
    probe_name = sorted(current["numerical_runtime"]["numeric_probe_pre_measurement"]["probes"])[0]
    current["numerical_runtime"]["numeric_probe_pre_measurement"]["probes"][probe_name][
        "output_sha256"] = "0" * 64
    target = tmp_path / "results" / "flow_gain_seeds.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(current) + "\n")
    refusals = reproduce.declared_numeric_runtime_refusals(tmp_path)
    assert refusals
    assert any("numerical_runtime" in refusal for refusal in refusals)


def test_container_negative_control_is_explicitly_host_conditional_and_fail_closed() -> None:
    source = (ROOT / "scripts/check_glibc_negative_control.py").read_text()
    assert "host_conditional" in source
    assert "glibc.tune.hwcaps" in source
    assert "glibc.cpu.hwcaps=-FMA" in source
    assert "return 77" in source
    assert "wrong_namespace_differs_from_canonical" in source
    assert "canonical_without_fma_item_differs_from_canonical" in source


def test_probe_contract_declares_exact_bit_rules_and_limits() -> None:
    contract, contract_sha256 = probes.load_contract(ROOT)
    assert contract_sha256 == "95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044"
    assert contract["schema_version"] == probes.CONTRACT_SCHEMA_VERSION
    assert contract["glibc_tunables"] == EXACT_GLIBC_TUNABLES
    assert contract["canonical_container"]["glibc"] == "2.36"
    assert "NaN payloads preserved" in contract["bit_rules"]["array"]
    assert "never float equality" in contract["bit_rules"]["comparison"]
    assert any("not proof that all dependency dispatch is controlled" in item
               for item in contract["limits"])
    assert any("raw CPUID" in item and "MXCSR" in item and "CPU errata" in item
               for item in contract["limits"])
    assert "torch_kernels" in contract["probes"]
    assert contract["probes"]["torch_kernels"]["input_schema"][
        "not_a_full_raft_inference_probe"] is True


@pytest.mark.parametrize("name", [
    "scalar_libm",
    "projection_project_small",
    "projection_unproject_small",
    "projection_analytic_flow_960",
    "render_pair_160",
    "opencv_farneback_160",
    "control_state_behavior",
])
def test_required_non_torch_probe_entries_exist(name: str) -> None:
    contract, _ = probes.load_contract(ROOT)
    assert name in contract["probes"]


def test_numpy_probe_coverage_is_exact_for_required_ufuncs_and_dtypes() -> None:
    contract, _ = probes.load_contract(ROOT)
    required = {
        f"numpy_ufunc_{operation}_{dtype}"
        for operation in ("arctan", "tan", "exp", "log", "sin", "cos", "sqrt", "hypot")
        for dtype in ("float64", "float32")
    }
    assert required <= set(contract["probes"])
    for name in required:
        entry = contract["probes"][name]
        assert entry["input_sha256"]
        assert entry["output_sha256"]
        assert entry["output_bytes"] > 0
        assert entry["output_descriptors"][0]["memory_order"] == "C"
        assert entry["output_descriptors"][0]["endianness"] == "little"


def test_canonical_container_marker_must_be_a_strict_json_object(tmp_path: Path) -> None:
    marker = tmp_path / "marker.json"
    marker.write_text('[]')
    assert any("not a JSON object" in item for item in canonical_container_mismatches(marker))
    marker.write_text('{"glibc":"2.36","glibc":"2.36"}')
    assert any("duplicate JSON object key" in item for item in canonical_container_mismatches(marker))
    marker.write_text('{"glibc":"2.36","image":"x","platform":"linux/amd64","python":"3.11.18","extra":true}')
    assert any("required exactly" in item for item in canonical_container_mismatches(marker))


def test_canonical_probe_contract_duplicate_keys_fail_strictly(tmp_path: Path) -> None:
    import canonical_numeric_probes as probe_module

    root = tmp_path / "probe-root"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "canonical_numeric_probe_contract.json").write_text(
        '{"schema_version":1,"schema_version":1}')
    with pytest.raises(probe_module.ProbeContractError, match="duplicate JSON object key"):
        probe_module.load_contract(root)


@pytest.mark.parametrize("bad_entry", [None, [], "x"])
def test_probe_contract_wrong_typed_entries_fail_typed(bad_entry: object) -> None:
    source = json.loads((ROOT / probes.CONTRACT_RELATIVE_PATH).read_text())
    first = next(iter(source["probes"]))
    source["probes"][first] = bad_entry
    with pytest.raises(probes.ProbeContractError, match="exact declared key set|not an object"):
        probes._check_contract_static(source)


def test_shape_valid_but_unpinned_probe_contract_bytes_are_refused(tmp_path: Path) -> None:
    source = json.loads((ROOT / probes.CONTRACT_RELATIVE_PATH).read_text())
    source["limits"] = list(source["limits"]) + ["shape-valid but unauthorized mutation"]
    contract_path = tmp_path / probes.CONTRACT_RELATIVE_PATH
    contract_path.parent.mkdir(parents=True)
    contract_path.write_text(json.dumps(source))
    with pytest.raises(probes.ProbeContractError, match="not the governed pinned bytes"):
        probes.expected_probe_manifest(tmp_path)


def test_probe_contract_wrong_output_descriptor_shape_fails_typed() -> None:
    source = json.loads((ROOT / probes.CONTRACT_RELATIVE_PATH).read_text())
    first = next(iter(source["probes"]))
    source["probes"][first]["output_descriptors"] = [{"dtype": "float32"}]
    with pytest.raises(probes.ProbeContractError, match="exact declared key set"):
        probes._check_contract_static(source)


def test_byte_probe_verification_applies_shape_admission_before_comparison(
        monkeypatch: pytest.MonkeyPatch) -> None:
    contract, _ = probes.load_contract(ROOT)
    probes._check_contract_static(contract)

    def entries(torch_only: bool) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(json.dumps({
            name: value for name, value in contract["probes"].items()
            if name.startswith(probes.TORCH_PROBE_PREFIX) == torch_only
        })))

    non_torch = entries(False)
    first_non_torch = next(iter(non_torch))
    non_torch[first_non_torch]["unexpected_control"] = "hostile"
    monkeypatch.setattr(probes, "non_torch_probe_entries", lambda: non_torch)
    with pytest.raises(probes.ProbeContractError,
                       match="actual non-torch probe readback is malformed"):
        probes.verify_non_torch_probes(ROOT)

    torch_entries = entries(True)
    first_torch = next(iter(torch_entries))
    shape = torch_entries[first_torch]["output_descriptors"][0]["shape"]
    shape[0] = bool(shape[0])
    monkeypatch.setattr(probes, "torch_probe_entries", lambda torch: torch_entries)
    with pytest.raises(probes.ProbeContractError,
                       match="actual torch probe readback is malformed"):
        probes.verify_torch_probes(object(), ROOT)


def test_probe_contract_descriptor_values_use_the_declared_vocabulary() -> None:
    source = json.loads((ROOT / probes.CONTRACT_RELATIVE_PATH).read_text())
    first = next(iter(source["probes"]))
    for key, value in (
            ("dtype", "complex256"),
            ("endianness", "middle"),
            ("memory_order", "astral"),
            ("nan_rule", "sometimes")):
        payload = json.loads(json.dumps(source))
        payload["probes"][first]["output_descriptors"][0][key] = value
        with pytest.raises(probes.ProbeContractError,
                           match="outside the declared descriptor vocabulary"):
            probes._check_contract_static(payload)


def test_probe_contract_schema_versions_and_top_level_keys_are_closed_and_exactly_typed() -> None:
    source = json.loads((ROOT / "scripts" / "canonical_numeric_probe_contract.json").read_text())

    def rejected(mutate: Callable[[dict[str, Any]], None]) -> None:
        payload = json.loads(json.dumps(source))
        mutate(payload)
        with pytest.raises(probes.ProbeContractError):
            probes._check_contract_static(payload)

    rejected(lambda payload: payload.update({"schema_version": True}))
    rejected(lambda payload: payload.update({"schema_version": 1.0}))
    rejected(lambda payload: payload.update({"input_generation_schema_version": True}))
    rejected(lambda payload: payload.update({"unexpected_shadow_evidence": True}))
    rejected(lambda payload: payload.pop("contract_name"))
    rejected(lambda payload: payload.pop("bit_rules"))
    rejected(lambda payload: payload.pop("limits"))
    rejected(lambda payload: payload.update({"contract_name": False}))
    rejected(lambda payload: payload.update({"bit_rules": "x"}))
    rejected(lambda payload: payload.update({"limits": {}}))
    rejected(lambda payload: payload.update({"limits": [False]}))


def test_probe_shape_shared_reference_cannot_mask_deep_logical_expansion() -> None:
    shared: dict[str, object] = {"x": 1}
    branch: dict[str, object] = shared
    for _ in range(63):
        branch = {"x": branch}
    assert not probes.probe_json_value_shape_valid(
        {"shared": shared, "deep": branch})
    assert not probes.probe_json_value_shape_valid(
        {"deep": branch, "shared": shared})


def test_probe_shape_and_exact_equality_reject_container_subclasses() -> None:
    class HostileDict(dict[str, object]):
        pass

    assert not probes.probe_json_value_shape_valid(HostileDict(a=1))
    assert not probes.exact_probe_json_equal(
        HostileDict(a=1), HostileDict(a=1))


def test_probe_scalar_and_schema_position_subclasses_are_not_exact_values() -> None:
    class LieStr(str):
        def __eq__(self, other: object) -> bool:
            return True

        def __ne__(self, other: object) -> bool:
            return False

        def __hash__(self) -> int:
            return str.__hash__(self)

    class HostileDict(dict[str, object]):
        pass

    class HostileList(list[object]):
        pass

    assert not probes.probe_json_value_shape_valid({"x": LieStr("abc")})
    assert not probes.exact_probe_json_equal({"x": LieStr("abc")}, {"x": LieStr("def")})
    assert probes.probe_entry_shape_failures(HostileDict())
    contract = json.loads((ROOT / "scripts/canonical_numeric_probe_contract.json").read_text())
    entry = copy.deepcopy(next(iter(contract["probes"].values())))
    entry["output_descriptors"] = HostileList(entry["output_descriptors"])
    assert probes.probe_entry_shape_failures({"probe": entry})


def test_d192_probe_entry_keys_and_digests_require_exact_builtin_str() -> None:
    """Subclassed keys or digest strings may not launder exact probe custody."""
    import canonical_numeric_probes as cnp

    entry = {
        "input_bytes": 1,
        "input_schema": {},
        "input_sha256": "a" * 64,
        "output_bytes": 1,
        "output_descriptors": [{
            "dtype": "float32", "endianness": "little", "memory_order": "C",
            "nan_rule": "exact IEEE-754 bit patterns; NaN payload bits are preserved",
            "shape": [1],
        }],
        "output_sha256": "b" * 64,
    }
    assert cnp.probe_entry_shape_failures({"p": dict(entry)}) == []

    class LaunderingKey(str):
        def __eq__(self, other: object) -> bool:
            return True

        def __ne__(self, other: object) -> bool:
            return False

        def __hash__(self) -> int:
            return str.__hash__(self)

    laundered = {LaunderingKey("input_bytes_UNEXPECTED"): 1,
                 **{key: value for key, value in entry.items() if key != "input_bytes"}}
    assert cnp.probe_entry_shape_failures({"p": laundered})

    class SubclassedString(str):
        pass

    subclassed_digest = dict(entry)
    subclassed_digest["input_sha256"] = SubclassedString("a" * 64)
    assert cnp.probe_entry_shape_failures({"p": subclassed_digest})

    subclassed_descriptor_key = dict(entry)
    subclassed_descriptor_key["output_descriptors"] = [{
        LaunderingKey("dtype_UNEXPECTED"): "float32",
        **{key: value for key, value in
           typing.cast(list[dict[str, object]], entry["output_descriptors"])[0].items()
           if key != "dtype"},
    }]
    assert cnp.probe_entry_shape_failures({"p": subclassed_descriptor_key})
