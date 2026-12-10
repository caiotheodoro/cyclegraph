"""Machine-readable scalar delta between two `flow_gain_seeds.json` artifacts.

The comparison is structural and exact over JSON scalar leaves. It does not decide whether a
change is scientifically important; it separates measurement paths from the provenance paths
added by D117 so a regeneration disclosure cannot hide exact differences behind a count.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from artifact_io import atomic_write_text

JsonScalar = str | int | float | bool | None

PROVENANCE_PREFIXES = (
    "/numerical_runtime/glibc_tunables",
    "/numerical_runtime/numeric_probe_pre_measurement",
    "/numerical_runtime/numeric_probe_pre_artifact_write",
    "/raft/numeric_probe_torch",
)
MEASUREMENT_PREFIXES = (
    "/farneback_by_width",
    "/farneback_fine_960",
    "/raft/by_width",
)


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def escape_token(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def scalar_leaves(value: Any, path: str = "") -> dict[str, JsonScalar]:
    if isinstance(value, dict):
        out: dict[str, JsonScalar] = {}
        for key, child in value.items():
            out.update(scalar_leaves(child, path + "/" + escape_token(str(key))))
        return out
    if isinstance(value, list):
        out = {}
        for index, child in enumerate(value):
            out.update(scalar_leaves(child, path + "/" + str(index)))
        return out
    if isinstance(value, (str, int, float, bool)) or value is None:
        return {path: value}
    raise TypeError(f"non-JSON scalar at {path}: {type(value).__name__}")


def classified(path: str) -> str:
    if any(path == prefix or path.startswith(prefix + "/") for prefix in PROVENANCE_PREFIXES):
        return "provenance"
    if any(path == prefix or path.startswith(prefix + "/") for prefix in MEASUREMENT_PREFIXES):
        return "measurement"
    return "other"


def scalar_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    old = scalar_leaves(before)
    new = scalar_leaves(after)
    out: dict[str, list[dict[str, Any]]] = {
        "measurement_scalar_differences": [],
        "provenance_scalar_differences": [],
        "other_scalar_differences": [],
        "measurement_key_additions": [],
        "provenance_key_additions": [],
        "other_key_additions": [],
        "measurement_key_removals": [],
        "provenance_key_removals": [],
        "other_key_removals": [],
    }
    for path in sorted(set(old) & set(new)):
        if old[path] == new[path] and type(old[path]) is type(new[path]):
            continue
        kind = classified(path)
        out[f"{kind}_scalar_differences"].append({
            "json_path": path,
            "before": old[path],
            "after": new[path],
        })
    for path in sorted(set(new) - set(old)):
        kind = classified(path)
        out[f"{kind}_key_additions"].append({"json_path": path, "after": new[path]})
    for path in sorted(set(old) - set(new)):
        kind = classified(path)
        out[f"{kind}_key_removals"].append({"json_path": path, "before": old[path]})
    return out


def compare_files(before_path: Path, after_path: Path, *, before_label: str | None = None,
                  after_label: str | None = None) -> dict[str, object]:
    before = json.loads(before_path.read_text())
    after = json.loads(after_path.read_text())
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise TypeError("both artifacts must be JSON objects")
    before_hash, before_bytes = sha256_file(before_path)
    after_hash, after_bytes = sha256_file(after_path)
    delta = scalar_delta(before, after)
    counts = {name: len(rows) for name, rows in delta.items()}
    return {
        "schema_version": 1,
        "comparison": "exact JSON scalar-leaf delta; slash paths use JSON Pointer escaping",
        "before": {
            "path": str(before_path) if before_label is None else before_label,
            "sha256": before_hash,
            "bytes": before_bytes,
        },
        "after": {
            "path": str(after_path) if after_label is None else after_label,
            "sha256": after_hash,
            "bytes": after_bytes,
        },
        "counts": counts,
        **delta,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--before-label")
    parser.add_argument("--after-label")
    args = parser.parse_args(argv)
    payload = json.dumps(
        compare_files(args.before, args.after,
                      before_label=args.before_label, after_label=args.after_label),
        indent=1) + "\n"
    if args.out is None:
        sys.stdout.write(payload)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(args.out, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
