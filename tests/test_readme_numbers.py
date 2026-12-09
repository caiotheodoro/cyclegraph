import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_registered_readme_numbers_match_their_artifacts() -> None:
    subprocess.run([sys.executable, "scripts/check_readme_numbers.py"], cwd=ROOT, check=True)


def test_registry_has_unique_ids_and_existing_artifacts() -> None:
    registry = json.loads((ROOT / "README-NUMBERS.json").read_text())
    ids = [entry["id"] for entry in registry["numbers"]]
    assert len(ids) == len(set(ids))
    for entry in registry["numbers"]:
        assert (ROOT / entry["source_path"]).exists()
        assert entry["readme_text"] in (ROOT / "README.md").read_text()
