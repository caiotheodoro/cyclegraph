"""Read-only verification of the hosted paper, dataset and Space.

This script is never part of `make validate`: it uses the network and reports what hosted
surfaces actually carry. It writes `results/hosted_copies.json` only when invoked with
`--write`; preparation branches do not commit a passing record because no external correction
has yet been uploaded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate as repo_validate  # noqa: E402
from artifact_io import atomic_write_text  # noqa: E402

ZENODO_RECORD = "24481779"
ZENODO_API = f"https://zenodo.org/api/records/{ZENODO_RECORD}"
DATASET_RAW = "https://huggingface.co/datasets/caiotheodoro/cyclegraph-flow-gain/raw/main/README.md"
DATASET_TREE = "https://huggingface.co/api/datasets/caiotheodoro/cyclegraph-flow-gain/tree/main/data"
SPACE_RAW = "https://huggingface.co/spaces/caiotheodoro/cyclegraph/raw/main/index.html"
EXPECTED_BANNER_PARTS = ("claims made with this data have been withdrawn",
                         "gain_seeds", "gain_seed_intervals")

Fetcher = Callable[[str], bytes]


def fetch_url(url: str, timeout: float = 30.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "cyclegraph-readonly-checker"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        data: bytes = response.read()
        return data


def pdf_text(pdf: bytes) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "paper.pdf"
        with path.open("wb") as handle:
            handle.write(pdf)
        out = subprocess.run(["pdftotext", str(path), "-"], capture_output=True,
                             text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError("pdftotext failed")
    return re.sub(r"-\n", "", out.stdout)


def evaluate_hosted(*, zenodo_api: bytes | None, zenodo_pdf: bytes | None,
                    dataset_card: bytes | None, dataset_tree: bytes | None,
                    space_html: bytes | None) -> dict[str, Any]:
    """Pure evaluation of fetched bytes, separated so tests never touch the network."""
    patterns = repo_validate.retracted_patterns((ROOT / "RETRACTED-PHRASES.txt").read_text())
    result: dict[str, Any] = {
        "what_this_is": "Read-only check of external hosted copies against the in-tree corrections.",
        "passes": True,
        "surfaces": {},
    }

    zenodo: dict[str, Any] = {"url": ZENODO_API, "status": "pass", "findings": []}
    if zenodo_api is None:
        zenodo.update(status="unreachable", findings=["record API could not be fetched"])
    else:
        try:
            record = json.loads(zenodo_api)
            zenodo["record_id"] = record.get("id")
            zenodo["concept_record_id"] = record.get("conceptrecid")
            zenodo["version"] = record.get("metadata", {}).get("version")
            if zenodo_pdf is None:
                zenodo["status"] = "incomplete"
                zenodo["findings"].append("no PDF file could be fetched")
            else:
                zenodo["pdf_md5"] = hashlib.md5(zenodo_pdf).hexdigest()  # noqa: S324
                hits = repo_validate.retracted_hits(pdf_text(zenodo_pdf), patterns)
                if hits:
                    zenodo["status"] = "stale"
                    zenodo["findings"].extend(hits)
        except (json.JSONDecodeError, RuntimeError, KeyError, TypeError) as error:
            zenodo["status"] = "unparseable"
            zenodo["findings"].append(str(error))
    result["surfaces"]["zenodo_paper"] = zenodo

    dataset: dict[str, Any] = {"url": DATASET_RAW, "status": "pass", "findings": []}
    if dataset_card is None:
        dataset.update(status="unreachable", findings=["dataset card could not be fetched"])
    else:
        card = dataset_card.decode("utf-8", errors="replace")
        missing = [part for part in EXPECTED_BANNER_PARTS if part not in card]
        hits = repo_validate.retracted_hits(card, patterns)
        if missing or hits:
            dataset["status"] = "stale"
            dataset["findings"].extend(f"banner missing: {part}" for part in missing)
            dataset["findings"].extend(hits)
    if dataset_tree is None:
        dataset["status"] = "incomplete" if dataset["status"] == "pass" else dataset["status"]
        dataset["findings"].append("data tree could not be fetched")
    else:
        try:
            tree = json.loads(dataset_tree)
            names = {item.get("path", "").rsplit("/", 1)[-1] for item in tree}
            for required in ("gain_seeds.jsonl", "gain_seed_intervals.jsonl"):
                if required not in names:
                    dataset["status"] = "stale"
                    dataset["findings"].append(f"missing data/{required}")
        except (json.JSONDecodeError, AttributeError, TypeError) as error:
            dataset["status"] = "unparseable"
            dataset["findings"].append(str(error))
    result["surfaces"]["hf_dataset"] = dataset

    space: dict[str, Any] = {"url": SPACE_RAW, "status": "pass", "findings": []}
    if space_html is None:
        space.update(status="unreachable", findings=["Space page could not be fetched"])
    else:
        html = space_html.decode("utf-8", errors="replace")
        hits = repo_validate.retracted_hits(html, patterns)
        if "seed-spread data" not in html or "docs/RETRACTIONS.md" not in html:
            space["status"] = "stale"
            space["findings"].append("correction banner absent")
        if hits:
            space["status"] = "stale"
            space["findings"].extend(hits)
    result["surfaces"]["hf_space"] = space

    result["passes"] = all(surface["status"] == "pass"
                           for surface in result["surfaces"].values())
    return result


def _optional(fetcher: Fetcher, url: str, errors: list[str]) -> bytes | None:
    try:
        return fetcher(url)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        errors.append(f"{url}: {error}")
        return None


def collect(fetcher: Fetcher = fetch_url) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    api = _optional(fetcher, ZENODO_API, errors)
    pdf: bytes | None = None
    if api is not None:
        try:
            record = json.loads(api)
            file_entry = next(f for f in record.get("files", [])
                              if str(f.get("key", "")).endswith(".pdf"))
            link = file_entry.get("links", {}).get("self")
            if isinstance(link, str):
                pdf = _optional(fetcher, link, errors)
        except (json.JSONDecodeError, StopIteration, AttributeError, TypeError) as error:
            errors.append(f"zenodo pdf discovery: {error}")
    return evaluate_hosted(
        zenodo_api=api,
        zenodo_pdf=pdf,
        dataset_card=_optional(fetcher, DATASET_RAW, errors),
        dataset_tree=_optional(fetcher, DATASET_TREE, errors),
        space_html=_optional(fetcher, SPACE_RAW, errors),
    ), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true",
                        help="write results/hosted_copies.json after the network check")
    args = parser.parse_args(argv)
    result, errors = collect()
    result["fetch_errors"] = errors
    print(json.dumps(result, indent=1))
    if args.write:
        out = ROOT / "results" / "hosted_copies.json"
        atomic_write_text(out, json.dumps(result, indent=1) + "\n")
        print(f"wrote {out}")
    return 0 if result["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
