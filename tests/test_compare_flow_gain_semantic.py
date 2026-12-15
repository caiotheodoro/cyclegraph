"""The semantic replication comparator fails closed and tolerates only contracted movement."""

from __future__ import annotations

import copy
import json
import statistics
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compare_flow_gain_semantic as compare  # noqa: E402

CONTRACT = ROOT / "scripts" / "semantic_reproduction_contract.json"
SEEDS = ROOT / "results" / "flow_gain_seeds.json"
INTERVALS = ROOT / "results" / "flow_gain_seed_intervals.json"


@pytest.fixture()
def contract() -> tuple[dict[str, Any], str]:
    return compare.load_semantic_contract(CONTRACT)


@pytest.fixture()
def seeds_payload() -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(SEEDS.read_text())
    return payload


def _spec(contract: tuple[dict[str, Any], str], artifact: str) -> dict[str, Any]:
    return compare.spec_for_artifact(contract[0], artifact)


def _write_pair(tmp_path: Path, reference: dict[str, Any], regenerated: dict[str, Any]) -> tuple[Path, Path]:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    before.write_text(json.dumps(reference, indent=1) + "\n")
    after.write_text(json.dumps(regenerated, indent=1) + "\n")
    return before, after


def _recompute_spread(
        arm: dict[str, Any], aggregate_key: str, source_key: str, count_key: str) -> None:
    values = [row[source_key] for row in arm["per_seed"] if row[source_key] is not None]
    arm[aggregate_key][count_key] = len(values)
    arm[aggregate_key]["mean"] = round(statistics.fmean(values), 4)
    arm[aggregate_key]["sd"] = round(statistics.stdev(values), 4) if len(values) > 1 else 0.0
    arm[aggregate_key]["min"] = round(min(values), 4)
    arm[aggregate_key]["max"] = round(max(values), 4)


def test_reference_compares_equal_to_itself(contract: tuple[dict[str, Any], str]) -> None:
    for artifact, path in (("results/flow_gain_seeds.json", SEEDS),
                           ("results/flow_gain_seed_intervals.json", INTERVALS)):
        report = compare.compare_artifact_files(path, path, _spec(contract, artifact))
        assert report["verdict"] == "pass"
        assert report["byte_equal"] is True
        assert report["movements"] == []


def test_every_quantized_rule_matches_real_leaves(contract: tuple[dict[str, Any], str]) -> None:
    """A dead tolerance pattern is a contract that does not say what it means."""
    payloads = {
        "results/flow_gain_seeds.json": json.loads(SEEDS.read_text()),
        "results/flow_gain_seed_intervals.json": json.loads(INTERVALS.read_text()),
    }

    def leaves(node: object, path: str = "") -> list[str]:
        if isinstance(node, dict):
            return [leaf for key, value in node.items() for leaf in leaves(value, f"{path}/{key}")]
        if isinstance(node, list):
            return [leaf for index, value in enumerate(node) for leaf in leaves(value, f"{path}/{index}")]
        return [path]

    for artifact, payload in payloads.items():
        spec = _spec(contract, artifact)
        paths = leaves(payload)
        for rule in spec["rules"]:
            matched = [path for path in paths if compare._matches(rule["pattern"], path)]
            assert matched, f"{artifact}: rule {rule['pattern']!r} matches no real leaf"


def test_one_displayed_unit_gain_movement_is_tolerated_and_visible(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """The exact CI-observed shape: one scalar at one least-significant displayed unit."""
    regenerated = copy.deepcopy(seeds_payload)
    gains = regenerated["farneback_by_width"]["960"]["per_seed"][3]["gains"]
    gains[0] = round(gains[0] + 0.0001, 4)
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "pass"
    assert report["byte_equal"] is False
    assert len(report["movements"]) == 1
    movement = report["movements"][0]
    assert movement["tolerance"] == 0.0001
    assert movement["abs_difference"] == pytest.approx(0.0001)


def test_two_displayed_units_fail(contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    regenerated = copy.deepcopy(seeds_payload)
    gains = regenerated["farneback_by_width"]["960"]["per_seed"][3]["gains"]
    gains[0] = round(gains[0] + 0.0002, 4)
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "fail"
    assert any("exceeds tolerance" in failure for failure in report["failures"])


def test_missing_key_extra_key_and_count_changes_fail_exactly(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    spec = _spec(contract, "results/flow_gain_seeds.json")

    missing = copy.deepcopy(seeds_payload)
    del missing["raft"]
    before, after = _write_pair(tmp_path, seeds_payload, missing)
    report = compare.compare_artifact_files(before, after, spec)
    assert report["verdict"] == "fail"
    assert any("absent in regenerated" in failure for failure in report["failures"])

    extra = copy.deepcopy(seeds_payload)
    extra["injected"] = True
    before, after = _write_pair(tmp_path, seeds_payload, extra)
    report = compare.compare_artifact_files(before, after, spec)
    assert report["verdict"] == "fail"
    assert any("unexpected extra key" in failure for failure in report["failures"])

    count = copy.deepcopy(seeds_payload)
    count["farneback_by_width"]["960"]["n_seeds"] += 1
    before, after = _write_pair(tmp_path, seeds_payload, count)
    report = compare.compare_artifact_files(before, after, spec)
    assert report["verdict"] == "fail"
    assert any("n_seeds" in failure for failure in report["failures"])


def test_identity_provenance_fields_are_exact(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    spec = _spec(contract, "results/flow_gain_seeds.json")
    mutations: list[Callable[[dict[str, Any]], object]] = [
        lambda doc: doc["raft"].update(torch_version="2.15.1+cpu"),
        lambda doc: doc["raft"].update(weights_sha256="0" * 64),
        lambda doc: doc["raft"].update(estimator="raft-large"),
        lambda doc: doc.update(seeds=doc["seeds"][:-1]),
        lambda doc: doc["farneback_by_width"]["960"].update(frame_size=[961, 540]),
        lambda doc: doc["farneback_by_width"]["960"]["by_displacement"][0].update(translation_m=0.006),
    ]
    for mutate in mutations:
        regenerated = copy.deepcopy(seeds_payload)
        mutate(regenerated)
        before, after = _write_pair(tmp_path, seeds_payload, regenerated)
        report = compare.compare_artifact_files(before, after, spec)
        assert report["verdict"] == "fail", mutations.index(mutate)


def test_nan_and_infinity_fail_closed(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    spec = _spec(contract, "results/flow_gain_seeds.json")
    for bad in (float("nan"), float("inf")):
        regenerated = copy.deepcopy(seeds_payload)
        regenerated["farneback_by_width"]["960"]["per_seed"][0]["gains"][0] = bad
        reference = copy.deepcopy(seeds_payload)
        # Even matching NaN on both sides is never reproduction evidence.
        reference["farneback_by_width"]["960"]["per_seed"][0]["gains"][0] = bad
        before, after = _write_pair(tmp_path, reference, regenerated)
        report = compare.compare_artifact_files(before, after, spec)
        assert report["verdict"] == "fail"
        assert any("nonstandard JSON numeric constant" in failure for failure in report["failures"])


def test_null_movement_fails(contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    regenerated = copy.deepcopy(seeds_payload)
    regenerated["farneback_fine_960"]["per_seed"][0]["knee_px"] = 12.345
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    reference_has_null = seeds_payload["farneback_fine_960"]["per_seed"][0]["knee_px"] is None
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    if reference_has_null:
        assert report["verdict"] == "fail"
        assert any("null mismatch" in failure for failure in report["failures"])


def test_unparseable_and_missing_inputs_fail_closed(
        contract: tuple[dict[str, Any], str], tmp_path: Path) -> None:
    spec = _spec(contract, "results/flow_gain_seeds.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    report = compare.compare_artifact_files(broken, broken, spec)
    assert report["verdict"] == "fail"
    absent = tmp_path / "absent.json"
    report = compare.compare_artifact_files(absent, absent, spec)
    assert report["verdict"] == "fail"


def test_contract_rejects_tolerant_or_absent_default(tmp_path: Path) -> None:
    payload = json.loads(CONTRACT.read_text())
    for artifact in payload["artifacts"].values():
        artifact["default_rule"] = {"rule": "quantized", "tolerance": 1.0, "justification": "x"}
    target = tmp_path / "bad.json"
    target.write_text(json.dumps(payload))
    with pytest.raises(compare.SemanticContractError):
        compare.load_semantic_contract(target, expected_sha256=None)

    payload = json.loads(CONTRACT.read_text())
    for artifact in payload["artifacts"].values():
        del artifact["default_rule"]
    target.write_text(json.dumps(payload))
    with pytest.raises(compare.SemanticContractError):
        compare.load_semantic_contract(target, expected_sha256=None)

    payload = json.loads(CONTRACT.read_text())
    for artifact in payload["artifacts"].values():
        for rule in artifact["rules"]:
            if rule["rule"] == "quantized":
                del rule["justification"]
                break
        break
    target.write_text(json.dumps(payload))
    with pytest.raises(compare.SemanticContractError):
        compare.load_semantic_contract(target, expected_sha256=None)


def test_knee_spread_uses_the_underlying_quantum(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """A 0.001 knee movement is inside tolerance; a hair above it is outside."""
    spec = _spec(contract, "results/flow_gain_seeds.json")
    for delta, verdict in ((0.001, "pass"), (0.0011, "fail")):
        regenerated = copy.deepcopy(seeds_payload)
        knee = regenerated["farneback_by_width"]["960"]["per_seed"][1]["knee_px"]
        if knee is None:
            continue
        regenerated["farneback_by_width"]["960"]["per_seed"][1]["knee_px"] = round(knee + delta, 4)
        # The comparator now also requires internal derived consistency: a tolerated per-seed
        # movement may propagate, but the aggregate cannot remain stale or move independently.
        _recompute_spread(regenerated["farneback_by_width"]["960"], "knee_px", "knee_px", "n_with_knee")
        before, after = _write_pair(tmp_path, seeds_payload, regenerated)
        report = compare.compare_artifact_files(before, after, spec)
        assert report["verdict"] == verdict, delta


def test_comparator_never_uses_byte_language_for_semantic_pass(capsys: pytest.CaptureFixture[str]) -> None:
    """Tolerance evidence must never be labelled byte reproduction."""
    source = (ROOT / "scripts" / "compare_flow_gain_semantic.py").read_text()
    assert "semantic replication pass" in source
    assert "byte reproduction pass" not in source


def test_unexplained_aggregate_spread_movement_fails_the_verifier_exploit(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """The exact verifier exploit: 25.8995 -> 25.9005 in one aggregate, with no per-seed movement.

    The underlying-input-quantum exception is scientifically real only when the aggregate is
    the deterministic derived value of moved per-seed rows. An independently edited aggregate
    is internally inconsistent and must fail even though 0.001 is inside that aggregate leaf's
    contract tolerance.
    """
    regenerated = copy.deepcopy(seeds_payload)
    aggregate = regenerated["raft"]["by_width"]["960"]["knee_px"]
    assert aggregate["mean"] == 25.8995
    aggregate["mean"] = 25.9005
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "fail"
    assert report["derived_spread_consistency"] == "checked"
    assert any("derived-spread consistency failure" in failure for failure in report["failures"])
    assert any("/raft/by_width/960/knee_px/mean" in failure for failure in report["failures"])


def test_consistent_per_seed_spread_movement_remains_the_only_quantum_exception(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """A positive control: recompute the aggregate after a one-quantum per-seed movement.

    This does not weaken the leaf rule; it proves the exception is attached to its scientific
    derivation. If the per-seed movement and the exactly recomputed aggregate both stay inside
    their own contracted quanta, the comparator reports them as enumerated tolerated movements.
    """
    regenerated = copy.deepcopy(seeds_payload)
    arm = regenerated["raft"]["by_width"]["960"]
    row = arm["per_seed"][0]
    assert row["knee_px"] == 22.794
    row["knee_px"] = round(row["knee_px"] + 0.001, 3)
    _recompute_spread(arm, "knee_px", "knee_px", "n_with_knee")
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "pass"
    assert len(report["movements"]) >= 2
    assert any(movement["json_path"] == "/raft/by_width/960/per_seed/0/knee_px"
               for movement in report["movements"])


def test_exact_probe_output_hash_mismatch_is_visible_diagnostic_not_failure(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """The structural correction: exact numerical probe bytes are provenance, not the science gate."""
    regenerated = copy.deepcopy(seeds_payload)
    probe = regenerated["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"]
    reference_hash = probe["output_sha256"]
    probe["output_sha256"] = "0" * 64 if reference_hash != "0" * 64 else "1" * 64
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "pass"
    assert report["movements"] == []
    assert len(report["diagnostics"]) == 1
    diagnostic = report["diagnostics"][0]
    assert diagnostic["json_path"] == "/raft/numeric_probe_torch/probes/torch_kernels/output_sha256"
    assert diagnostic["reference"] == reference_hash
    assert "not a measurement value" in diagnostic["classification"]


def test_probe_diagnostics_never_hide_measurement_movement_beyond_tolerance(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """Exact-probe provenance may differ while the scientific comparator remains the hard gate."""
    regenerated = copy.deepcopy(seeds_payload)
    probe = regenerated["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"]
    probe["output_sha256"] = "0" * 64 if probe["output_sha256"] != "0" * 64 else "1" * 64
    gains = regenerated["farneback_by_width"]["960"]["per_seed"][3]["gains"]
    gains[0] = round(gains[0] + 0.0002, 4)
    before, after = _write_pair(tmp_path, seeds_payload, regenerated)
    report = compare.compare_artifact_files(before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "fail"
    assert report["diagnostics"]
    assert any("exceeds tolerance" in failure for failure in report["failures"])


def test_probe_fixed_inputs_shapes_lengths_and_runtime_settings_still_fail_exactly(
        contract: tuple[dict[str, Any], str], seeds_payload: dict[str, Any], tmp_path: Path) -> None:
    """Only the output hash is diagnostic; malformed probes or control-state changes fail closed."""
    spec = _spec(contract, "results/flow_gain_seeds.json")

    def assert_fails(mutate: Callable[[dict[str, Any]], object]) -> None:
        regenerated = copy.deepcopy(seeds_payload)
        mutate(regenerated)
        before, after = _write_pair(tmp_path, seeds_payload, regenerated)
        report = compare.compare_artifact_files(before, after, spec)
        assert report["verdict"] == "fail"
        assert report["diagnostics"] == []

    assert_fails(lambda doc: doc["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"].update(
        input_sha256="0" * 64))
    assert_fails(lambda doc: doc["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"].update(
        output_sha256="not-a-sha256"))
    assert_fails(lambda doc: doc["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"].update(
        output_bytes=1))
    assert_fails(lambda doc: doc["raft"]["numeric_probe_torch"]["probes"]["torch_kernels"][
        "output_descriptors"][0].update(shape=[1, 1]))
    assert_fails(lambda doc: doc["raft"].update(torch_num_threads=2))
    assert_fails(lambda doc: doc["raft"].update(torch_deterministic_algorithms=False))


def test_diagnostic_rule_kind_is_confined_to_fixed_probe_output_hashes(
        contract: tuple[dict[str, Any], str], tmp_path: Path) -> None:
    """A future attempt to mark measurement numerics diagnostic fails before comparison."""
    weakened = copy.deepcopy(contract[0])
    rules = weakened["artifacts"]["results/flow_gain_seeds.json"]["rules"]
    measurement_rule = copy.deepcopy(rules[0])
    measurement_rule["pattern"] = "/farneback_by_width/*/by_displacement/*/hand_displacement_px/diagnostic_shadow"
    measurement_rule["rule"] = "diagnostic"
    rules.append(measurement_rule)
    path = tmp_path / "weakened-contract.json"
    path.write_text(json.dumps(weakened))
    with pytest.raises(compare.SemanticContractError, match="not a fixed numerical-probe"):
        compare.load_semantic_contract(path, expected_sha256=None)


def test_governed_contract_hash_is_pinned_and_duplicate_keys_fail(tmp_path: Path) -> None:
    contract, digest = compare.load_semantic_contract(CONTRACT)
    assert digest == compare.SEMANTIC_CONTRACT_SHA256
    assert contract["schema_version"] == 2
    mutated = tmp_path / "semantic-contract-shadow-fixture.json"
    try:
        mutated.write_bytes(CONTRACT.read_bytes().replace(b'"schema_version": 2', b'"schema_version": 3', 1))
        with pytest.raises(compare.SemanticContractError, match="hash"):
            compare.load_semantic_contract(mutated)
    finally:
        mutated.unlink(missing_ok=True)

    duplicate = tmp_path / "semantic-contract-duplicate-fixture.json"
    try:
        duplicate.write_bytes(b'{"schema_version": 2, "schema_version": 2, "artifacts": {}}')
        with pytest.raises(compare.SemanticContractError, match="duplicate JSON object key"):
            compare.load_semantic_contract(duplicate, expected_sha256=None)
    finally:
        duplicate.unlink(missing_ok=True)


def test_contract_rejects_duplicate_and_overlapping_rule_patterns(tmp_path: Path) -> None:
    base = json.loads(CONTRACT.read_text())
    artifact = "results/flow_gain_seeds.json"
    original_rules = base["artifacts"][artifact]["rules"]

    duplicate = copy.deepcopy(base)
    duplicate["artifacts"][artifact]["rules"] = [copy.deepcopy(original_rules[0]),
                                                 copy.deepcopy(original_rules[0])]
    target = tmp_path / "duplicate-rule.json"
    target.write_text(json.dumps(duplicate))
    with pytest.raises(compare.SemanticContractError, match="duplicate rule pattern"):
        compare.load_semantic_contract(target, expected_sha256=None)

    overlap = copy.deepcopy(base)
    first = copy.deepcopy(original_rules[0])
    second = copy.deepcopy(original_rules[0])
    first["pattern"] = "/a/*/c"
    second["pattern"] = "/a/b/*"
    first["rule"] = second["rule"] = "exact"
    first.pop("tolerance", None)
    second.pop("tolerance", None)
    first.pop("justification", None)
    second.pop("justification", None)
    overlap["artifacts"][artifact]["rules"] = [first, second]
    target.write_text(json.dumps(overlap))
    with pytest.raises(compare.SemanticContractError, match="overlapping rule patterns"):
        compare.load_semantic_contract(target, expected_sha256=None)


def test_semantic_artifact_duplicate_keys_fail_before_comparison(tmp_path: Path) -> None:
    spec = compare.spec_for_artifact(
        compare.load_semantic_contract(CONTRACT)[0], "results/flow_gain_seeds.json")
    duplicate = tmp_path / "duplicate-artifact.json"
    duplicate.write_bytes(b'{"seeds": [0], "seeds": [1]}')
    report = compare.compare_artifact_files(duplicate, duplicate, spec)
    assert report["verdict"] == "fail"
    assert any("duplicate JSON object key" in failure for failure in report["failures"])


def test_contract_schema_is_closed_to_unknown_keys(tmp_path: Path) -> None:
    base = json.loads(CONTRACT.read_text())
    mutated = copy.deepcopy(base)
    mutated["operator_note"] = "not governed input"
    target = tmp_path / "semantic-contract-extra-key.json"
    target.write_text(json.dumps(mutated))
    with pytest.raises(compare.SemanticContractError, match="keys are"):
        compare.load_semantic_contract(target, expected_sha256=None)

    mutated = copy.deepcopy(base)
    artifact = "results/flow_gain_seeds.json"
    mutated["artifacts"][artifact]["rules"][0]["operator_note"] = "not governed input"
    target.write_text(json.dumps(mutated))
    with pytest.raises(compare.SemanticContractError, match="required exactly"):
        compare.load_semantic_contract(target, expected_sha256=None)



def test_contract_wrong_typed_rule_kind_is_a_typed_schema_failure(tmp_path: Path) -> None:
    base = json.loads(CONTRACT.read_text())
    artifact = "results/flow_gain_seeds.json"
    base["artifacts"][artifact]["rules"][0]["rule"] = []
    target = tmp_path / "semantic-contract-hostile-rule-type.json"
    target.write_text(json.dumps(base))
    with pytest.raises(compare.SemanticContractError, match="unknown rule kind"):
        compare.load_semantic_contract(target, expected_sha256=None)



def test_contract_boolean_quantized_tolerance_is_a_typed_schema_failure(tmp_path: Path) -> None:
    base = json.loads(CONTRACT.read_text())
    artifact = "results/flow_gain_seeds.json"
    quantized = next(rule for rule in base["artifacts"][artifact]["rules"] if rule["rule"] == "quantized")
    quantized["tolerance"] = True
    target = tmp_path / "semantic-contract-hostile-tolerance.json"
    target.write_text(json.dumps(base))
    with pytest.raises(compare.SemanticContractError, match="has no numeric tolerance"):
        compare.load_semantic_contract(target, expected_sha256=None)


def test_derived_spread_recomputation_uses_exact_numeric_types() -> None:
    expected_values = [1.0]
    exact = {"mean": 1.0, "sd": 0.0, "min": 1.0, "max": 1.0}
    assert compare._spread_leaf_mismatches(dict(exact), expected_values, "/x", "reference") == []
    for key in exact:
        for mutated_value in (1, True) if exact[key] == 1.0 else (0, False):
            mutated = dict(exact)
            mutated[key] = mutated_value
            assert compare._spread_leaf_mismatches(mutated, expected_values, "/x", "reference")


def test_quantized_numeric_comparison_rejects_numeric_type_changes(tmp_path: Path, contract: tuple[dict[str, Any], str]) -> None:
    reference = json.loads(SEEDS.read_text())
    regenerated = copy.deepcopy(reference)
    leaf = regenerated["farneback_by_width"]["1440"]["knee_px"]
    leaf["sd"] = int(leaf["sd"]) if float(leaf["sd"]).is_integer() else int(leaf["sd"])
    before, after = _write_pair(tmp_path, reference, regenerated)
    report = compare.compare_artifact_files(
        before, after, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "fail"
    assert any("type changed" in failure for failure in report["failures"])


def test_derived_spread_source_leaves_require_producer_float_types(seeds_payload: dict[str, Any]) -> None:
    arm = copy.deepcopy(seeds_payload["farneback_fine_960"])
    row = arm["per_seed"][0]
    row["half_crossing_px"] = int(row["half_crossing_px"])
    assert compare._arm_spread_consistency_failures(arm, "/x", "reference")

    arm = copy.deepcopy(seeds_payload["farneback_fine_960"])
    gains = arm["per_seed"][0]["gains"]
    gains[0] = int(gains[0])
    assert compare._arm_spread_consistency_failures(arm, "/x", "reference")


def test_zero_source_aggregate_carrying_spread_leaves_is_producer_impossible(
        contract: tuple[dict[str, Any], str], tmp_path: Path) -> None:
    """An empty per-seed source yields only the count key from the producer; a zero-source
    aggregate carrying spread leaves is internally impossible and must not pass."""
    payload = json.loads(SEEDS.read_text())

    def zero_source_aggregates(node: object, path: str = "") -> list[tuple[str, dict[str, Any]]]:
        found: list[tuple[str, dict[str, Any]]] = []
        if isinstance(node, dict):
            count_keys = {"n_with_knee", "n_with_crossing", "n_with_floor"}
            if count_keys & set(node):
                count_key = next(iter(count_keys & set(node)))
                if node.get(count_key) == 0:
                    found.append((path, node))
            for key, value in node.items():
                found.extend(zero_source_aggregates(value, f"{path}/{key}"))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                found.extend(zero_source_aggregates(value, f"{path}/{index}"))
        return found

    def first_knee_node(node: object) -> dict[str, Any] | None:
        if isinstance(node, dict):
            if "n_with_knee" in node and isinstance(node.get("n_with_knee"), int):
                return node
            for value in node.values():
                found = first_knee_node(value)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = first_knee_node(value)
                if found is not None:
                    return found
        return None

    def null_knee_sources(node: object) -> None:
        if isinstance(node, dict):
            if "knee_px" in node and isinstance(node.get("knee_px"), (int, float)):
                node["knee_px"] = None
            for value in node.values():
                null_knee_sources(value)
        elif isinstance(node, list):
            for value in node:
                null_knee_sources(value)

    null_knee_sources(payload)
    aggregate = first_knee_node(payload)
    assert aggregate is not None, "fixture carries no knee aggregate; the regression is vacuous"
    count_key = "n_with_knee"
    aggregate[count_key] = 0
    for leaf in ("mean", "sd", "min", "max"):
        aggregate[leaf] = 999.0
    reference = tmp_path / "reference.json"
    regenerated = tmp_path / "regenerated.json"
    reference.write_text(json.dumps(payload))
    regenerated.write_text(json.dumps(payload))
    report = compare.compare_artifact_files(reference, regenerated, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "fail"
    assert any("producer-impossible" in failure for failure in report["failures"])


def test_zero_source_count_only_aggregate_is_clean(
        contract: tuple[dict[str, Any], str], tmp_path: Path) -> None:
    payload = json.loads(SEEDS.read_text())
    reference = tmp_path / "reference.json"
    reference.write_text(json.dumps(payload))
    report = compare.compare_artifact_files(reference, reference, _spec(contract, "results/flow_gain_seeds.json"))
    assert report["verdict"] == "pass"
