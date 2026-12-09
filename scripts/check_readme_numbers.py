"""Check that registered README numbers match the artifacts named in README-NUMBERS.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "README-NUMBERS.json"


def lookup(obj: Any, pointer: str) -> Any:
    cur = obj
    for part in pointer.split("."):
        if part == "derived":
            continue
        if part == "count_status":
            cur = {row["status"]: sum(1 for x in obj["claims"] if x["status"] == row["status"])
                   for row in obj["claims"]}
            continue
        if isinstance(cur, dict):
            cur = cur[part]
        else:
            raise KeyError(pointer)
    return cur


def check() -> list[str]:
    registry = json.loads(REGISTRY.read_text())
    readme = (ROOT / "README.md").read_text()
    errors: list[str] = []
    seen: set[str] = set()
    for entry in registry["numbers"]:
        eid = entry["id"]
        if eid in seen:
            errors.append(f"{eid}: duplicate registry id")
        seen.add(eid)
        if entry["readme_text"] not in readme:
            errors.append(f"{eid}: README text not found: {entry['readme_text']}")
        path = ROOT / entry["source_path"]
        if not path.exists():
            errors.append(f"{eid}: missing artifact {entry['source_path']}")
            continue
        try:
            actual = lookup(json.loads(path.read_text()), entry["jsonpath"])
        except (KeyError, TypeError):
            errors.append(f"{eid}: missing jsonpath {entry['jsonpath']} in {entry['source_path']}")
            continue
        if actual != entry["expected"]:
            errors.append(f"{eid}: artifact has {actual!r}, registry expects {entry['expected']!r}")
    return errors


def main() -> int:
    errors = check()
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("readme-numbers: registered README numbers match their artifacts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
