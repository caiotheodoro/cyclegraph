"""Read-only network check for `results/external_figures.json`.

This script is deliberately outside `make validate`: it fetches live or commit-pinned external
bytes. The offline gate checks only the registry's schema and local-file hashes. Use this by
hand, or from an explicit manually dispatched workflow, when network access is appropriate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "results" / "external_figures.json"
USER_AGENT = "cyclegraph-external-figures-readonly-checker"

Fetcher = Callable[[str], bytes]


def fetch_url(url: str, timeout: float = 30.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return cast(bytes, response.read())


def _quote_findings(entry: dict[str, Any], text: str) -> list[str]:
    findings: list[str] = []
    for record in entry.get("exact_quotes", []):
        quote = str(record.get("quote", ""))
        if quote and quote not in text:
            findings.append(f"quote absent at lines {record.get('lines')}: {quote[:80]!r}")
    for name, figure in entry.get("figures", {}).items():
        quote = str(figure.get("quote", ""))
        if quote and quote not in text:
            findings.append(f"figure {name} quote absent: {quote[:80]!r}")
    return findings


def evaluate_entry(entry: dict[str, Any], body: bytes | None, *, root: Path = ROOT) -> dict[str, Any]:
    """Evaluate one entry against already-fetched bytes; no network here."""
    result: dict[str, Any] = {
        "name": entry.get("name"),
        "kind": entry.get("kind"),
        "url": entry.get("url"),
        "status": "pass",
        "findings": [],
    }
    findings: list[str] = result["findings"]

    if entry.get("kind") == "tracked_file_bytes":
        rel = entry.get("path_in_repo")
        if not isinstance(rel, str) or not rel:
            result["status"] = "fail"
            findings.append("tracked_file_bytes entry has no path_in_repo")
            return result
        path = root / rel
        if not path.exists():
            result["status"] = "fail"
            findings.append(f"local file missing: {rel}")
            return result
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        result["local_sha256"] = actual
        if actual != entry.get("sha256"):
            result["status"] = "fail"
            findings.append(f"local sha256 {actual} != registry {entry.get('sha256')}")
        return result

    if body is None:
        result["status"] = "unreachable"
        findings.append("URL could not be fetched")
        return result

    if entry.get("hash_candidate") == "GET_COMMIT_PINNED_RAW_SHA256":
        actual = hashlib.sha256(body).hexdigest()
        result["fetched_sha256"] = actual
        if actual != entry.get("sha256"):
            result["status"] = "fail"
            findings.append(f"fetched sha256 {actual} != registry {entry.get('sha256')}")
        text = body.decode("utf-8", errors="replace")
        findings.extend(_quote_findings(entry, text))
        if findings:
            result["status"] = "fail"
        return result

    if str(entry.get("hash_candidate", "")).startswith("not_applicable"):
        result["status"] = "dynamic_reachable"
        result["fetched_bytes"] = len(body)
        findings.append("dynamic surface fetched; no byte equality is claimed")
        return result

    result["status"] = "fail"
    findings.append(f"unknown hash candidate {entry.get('hash_candidate')!r}")
    return result


def consistency_findings(registry: dict[str, Any]) -> list[str]:
    """Flattened figure records must be exact copies of their commit-pinned entry metadata."""
    entries = {entry.get("name"): entry for entry in registry.get("entries", [])}
    findings: list[str] = []
    for name, figure in registry.get("figures", {}).items():
        entry = entries.get(figure.get("entry"))
        if entry is None:
            findings.append(f"{name}: unknown source entry {figure.get('entry')!r}")
            continue
        for field in ("repository", "commit", "path"):
            if figure.get(field) != entry.get(field):
                findings.append(f"{name}: {field} does not match {entry.get('name')}")
        if not figure.get("line") or not figure.get("quote"):
            findings.append(f"{name}: line and quote are required")
    return findings


def sibling_source_bytes(entry: dict[str, Any], sibling_root: Path) -> tuple[bytes | None, str | None]:
    """Read a commit-pinned sibling source checkout, refusing a mismatched revision.

    The docs' normal layout has `vernier` checked out beside `cyclegraph`. A sibling is evidence
    only when its HEAD is exactly the registry commit; otherwise the checker must not silently
    substitute whatever branch happens to be present.
    """
    if entry.get("repository") != "caiotheodoro/vernier":
        return None, None
    path = sibling_root / str(entry.get("path"))
    if not path.exists():
        return None, f"sibling source file missing: {path}"
    proc = subprocess.run(["git", "-C", str(sibling_root), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None, f"sibling revision cannot be read: {sibling_root}"
    head = proc.stdout.strip()
    if head != entry.get("commit"):
        return None, f"sibling HEAD {head} != pinned commit {entry.get('commit')}"
    return path.read_bytes(), None


def evaluate_registry(registry: dict[str, Any], fetcher: Fetcher | None = None, *,
                      root: Path = ROOT, sibling_root: Path | None = None) -> dict[str, Any]:
    """Check every registry entry. A fetcher is injectable so tests are offline."""
    out: dict[str, Any] = {
        "what_this_is": "Read-only check of results/external_figures.json.",
        "passes": True,
        "entries": [],
        "fetch_errors": [],
        "consistency_findings": consistency_findings(registry),
    }
    if out["consistency_findings"]:
        out["passes"] = False
    for entry in registry.get("entries", []):
        body: bytes | None = None
        sibling_error: str | None = None
        if entry.get("kind") != "tracked_file_bytes":
            if sibling_root is not None and sibling_root.exists():
                body, sibling_error = sibling_source_bytes(entry, sibling_root)
            if sibling_error is None and body is None:
                if fetcher is None:
                    out["passes"] = False
                    body = None
                else:
                    try:
                        body = fetcher(str(entry.get("url")))
                    except (urllib.error.URLError, TimeoutError, OSError) as error:
                        out["fetch_errors"].append(f"{entry.get('url')}: {error}")
                        body = None
        if sibling_error is not None:
            checked = {
                "name": entry.get("name"),
                "kind": entry.get("kind"),
                "url": entry.get("url"),
                "status": "fail",
                "findings": [sibling_error],
            }
        else:
            checked = evaluate_entry(entry, body, root=root)
        if checked["status"] == "fail" or checked["status"] == "unreachable":
            out["passes"] = False
        out["entries"].append(checked)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the machine-readable report")
    parser.add_argument("--sibling-root", type=Path, default=ROOT.parent / "vernier",
                        help="vernier checkout to prefer for commit-pinned source entries")
    args = parser.parse_args(argv)
    registry = json.loads(REGISTRY.read_text())
    report = evaluate_registry(registry, fetch_url, root=ROOT, sibling_root=args.sibling_root)
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for entry in report["entries"]:
            print(f"{entry['status']}: {entry['name']}")
            for finding in entry["findings"]:
                print(f"  {finding}")
        for error in report["fetch_errors"]:
            print(f"fetch error: {error}", file=sys.stderr)
    return 0 if report["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
