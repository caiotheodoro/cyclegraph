import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent


def load_checker() -> Any:
    spec = importlib.util.spec_from_file_location(
        "check_external_figures", ROOT / "scripts" / "check_external_figures.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def registry() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((ROOT / "results" / "external_figures.json").read_text()))


def test_external_figure_registry_schema_and_local_hash() -> None:
    data = registry()
    assert data["entries"]
    names = [entry["name"] for entry in data["entries"]]
    assert len(names) == len(set(names))
    for entry in data["entries"]:
        assert entry["url"].startswith("https://")
        assert entry["owner_approval"] in {"owner-upload", "public_process"}
        assert entry["hash_candidate"]
        if entry["path_in_repo"] and entry["hash_candidate"] == "POST_SHA256":
            blob = (ROOT / entry["path_in_repo"]).read_bytes()
            assert hashlib.sha256(blob).hexdigest() == entry["sha256"]
        if entry["path_in_repo"] == "docs/PRE-REGISTRATION.md":
            assert entry["hash_candidate"] == "POST_SHA256"


def test_vernier_figures_are_commit_pinned_and_carry_line_quotes() -> None:
    entry = next(e for e in registry()["entries"] if e["name"] == "vernier_upstream_findings_f12")
    assert entry["repository"] == "caiotheodoro/vernier"
    assert entry["commit"]
    assert entry["commit"] in entry["url"]
    assert entry["url"].startswith("https://raw.githubusercontent.com/")
    assert "/main/" not in entry["url"]
    assert entry["path"] == "docs/UPSTREAM-FINDINGS.md"
    assert entry["sha256"]
    figures = entry["figures"]
    assert figures["workers_published"]["value"] == 2153
    assert figures["workers_shipped"]["value"] == 2144
    assert figures["clips_manifest"]["value"] == 192903
    assert figures["factories"]["value"] == 85
    for figure in figures.values():
        assert figure["lines"]
        assert figure["line"] == figure["lines"][0]
        assert figure["quote"]
        assert figure["repository"] == entry["repository"]
        assert figure["commit"] == entry["commit"]
        assert figure["path"] == entry["path"]
    flattened = registry()["figures"]
    assert flattened["vernier_f12_workers_published"]["value"] == 2153
    assert flattened["vernier_f12_workers_published"]["source_figure"] == "workers_published"
    assert flattened["vernier_f12_workers_published"]["commit"] == entry["commit"]
    assert flattened["vernier_f12_workers_published"]["path"] == entry["path"]
    assert flattened["vernier_f12_workers_published"]["line"]
    assert flattened["vernier_f12_workers_published"]["quote"]


def test_dynamic_surfaces_are_not_pretended_to_be_byte_pinned() -> None:
    dynamic = [entry for entry in registry()["entries"] if entry["sha256"] is None]
    assert dynamic
    assert all(entry["hash_candidate"].startswith("not_applicable") for entry in dynamic)


def test_external_figure_artifact_is_not_gitignored() -> None:
    assert "!results/external_figures.json" in (ROOT / ".gitignore").read_text().splitlines()


def test_checker_rejects_flattened_figure_metadata_drift() -> None:
    checker = load_checker()
    data = registry()
    assert checker.consistency_findings(data) == []
    drifted = json.loads(json.dumps(data))
    drifted["figures"]["vernier_f12_workers_published"]["commit"] = "0" * 40
    assert any("commit" in finding for finding in checker.consistency_findings(drifted))


def test_checker_rejects_flattened_figure_value_drift() -> None:
    checker = load_checker()
    drifted = json.loads(json.dumps(registry()))
    drifted["figures"]["vernier_f12_workers_published"]["value"] = 9999
    findings = checker.consistency_findings(drifted)
    assert any("at value" in finding for finding in findings)


def test_checker_rejects_coordinated_value_drift_away_from_the_quote() -> None:
    checker = load_checker()
    drifted = json.loads(json.dumps(registry()))
    entry = next(e for e in drifted["entries"] if e["name"] == "vernier_upstream_findings_f12")
    entry["figures"]["workers_published"]["value"] = 9999
    drifted["figures"]["vernier_f12_workers_published"]["value"] = 9999
    findings = checker.consistency_findings(drifted)
    assert any("value is not present in its quote" in finding for finding in findings)


def test_validate_external_figure_gate_surfaces_consistency_failure(monkeypatch: Any) -> None:
    import sys
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), *sys.path])
    import external_figure_consistency
    import validate

    monkeypatch.setattr(external_figure_consistency, "consistency_findings",
                        lambda _registry: ["flattened value drift"])
    assert validate.gate_external_figure_consistency() == [
        "external-figures: flattened value drift"]


def test_checker_pure_evaluation_detects_changed_or_incomplete_pinned_bytes() -> None:
    checker = load_checker()
    entry = next(e for e in registry()["entries"] if e["name"] == "vernier_upstream_findings_f12")
    good = (
        '"10,000 hours of egocentric video\nfrom 2,153 workers across 85 factories '
        '(Egocentric-10K)"\n'
        "| Distinct `(factory_id, worker_id)` in the manifest's 192,903 clip sidecars | 2,144 |\n"
        "| 85 factories | 85 | 0 |\n"
        "| ~10,000 hours | 10,000.13 recorded hours | +0.001% |\n"
        "| 192,900 clips (D003) | 192,903 | +3 |\n"
        "| **2,153 workers** | **2,144** | **-9 (-0.42%)** |\n"
        "found **2,144** distinct\n"
        "2,153 workers\n192,903 clip sidecars\n192,900 clips\n85 factories\n"
        "10,000 hours\n10,000.13 recorded hours\n"
    ).encode()
    # Force the hash field to agree with the fixture so quote checking is what varies.
    fixed = dict(entry)
    fixed["sha256"] = hashlib.sha256(good).hexdigest()
    assert checker.evaluate_entry(fixed, good, root=ROOT)["status"] == "pass"
    wrong_hash = checker.evaluate_entry(entry, good, root=ROOT)
    assert wrong_hash["status"] == "fail"
    assert any("sha256" in finding for finding in wrong_hash["findings"])
    mutated = good.replace(b"2,144", b"2,999", 1)
    fixed["sha256"] = hashlib.sha256(mutated).hexdigest()
    failed = checker.evaluate_entry(fixed, mutated, root=ROOT)
    assert failed["status"] == "fail"
    assert any("quote absent" in finding for finding in failed["findings"])
    unreachable = checker.evaluate_entry(fixed, None, root=ROOT)
    assert unreachable["status"] == "unreachable"


def test_design_v2_cites_the_frozen_protocol_without_a_stale_fixed_version() -> None:
    text = (ROOT / "docs" / "DESIGN-V2.md").read_text()
    assert "docs/PRE-REGISTRATION.md`; see its `## Amendments`" in text
    assert "docs/PRE-REGISTRATION.md` v1.5.0" not in text
    assert "docs/PRE-REGISTRATION.md` (v1.7.0)" not in text
