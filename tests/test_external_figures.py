import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_external_figure_registry_schema_and_local_hash() -> None:
    registry = json.loads((ROOT / "results" / "external_figures.json").read_text())
    assert registry["entries"]
    names = [entry["name"] for entry in registry["entries"]]
    assert len(names) == len(set(names))
    for entry in registry["entries"]:
        assert entry["url"].startswith("https://")
        assert entry["owner_approval"] in {"owner-upload", "public_process"}
        assert entry["hash_candidate"]
        if entry["path_in_repo"] and entry["hash_candidate"] == "POST_SHA256":
            data = (ROOT / entry["path_in_repo"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        if entry["path_in_repo"] == "docs/PRE-REGISTRATION.md":
            assert entry["hash_candidate"] == "POST_SHA256"


def test_dynamic_surfaces_are_not_pretended_to_be_byte_pinned() -> None:
    registry = json.loads((ROOT / "results" / "external_figures.json").read_text())
    dynamic = [entry for entry in registry["entries"] if entry["sha256"] is None]
    assert dynamic
    assert all(entry["hash_candidate"].startswith("not_applicable") for entry in dynamic)


def test_design_v2_cites_the_current_frozen_protocol_version() -> None:
    text = (ROOT / "docs" / "DESIGN-V2.md").read_text()
    assert "docs/PRE-REGISTRATION.md` (v1.7.0)" in text
    assert "docs/PRE-REGISTRATION.md` v1.5.0" not in text
