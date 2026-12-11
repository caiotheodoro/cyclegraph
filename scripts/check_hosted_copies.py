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
COMMITTED_PDF = ROOT / "paper" / "cyclegraph.pdf"
DATASET_RAW = "https://huggingface.co/datasets/caiotheodoro/cyclegraph-flow-gain/raw/main/README.md"
DATASET_TREE = "https://huggingface.co/api/datasets/caiotheodoro/cyclegraph-flow-gain/tree/main/data"
SPACE_RAW = "https://huggingface.co/spaces/caiotheodoro/cyclegraph/raw/main/index.html"
EXPECTED_BANNER_PARTS = ("6 claims made with this data have been withdrawn",
                         "gain_seeds", "gain_seed_intervals")
EXPECTED_SPACE_PARTS = ("seed-spread data", "docs/RETRACTIONS.md", "entries R1 to R6",
                        "static-camera")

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


def md5_hex(data: bytes) -> str:
    """MD5 is the checksum format Zenodo publishes; equality is byte equality here."""
    return hashlib.md5(data).hexdigest()  # noqa: S324


def committed_pdf_md5() -> str:
    return md5_hex(COMMITTED_PDF.read_bytes())


def json_object(data: bytes, label: str) -> dict[str, Any]:
    value = json.loads(data)
    if not isinstance(value, dict):
        raise TypeError(f"{label} is not a JSON object")
    return value


def _identifier(value: Any) -> str:
    return "" if value is None else str(value)


def _metadata_version(record: dict[str, Any]) -> Any:
    metadata = record.get("metadata")
    return metadata.get("version") if isinstance(metadata, dict) else None


def zenodo_latest_link(record: dict[str, Any]) -> str | None:
    """The exact latest-version resolver Zenodo itself publishes for a record."""
    links = record.get("links")
    if not isinstance(links, dict):
        return None
    link = links.get("latest")
    return link if isinstance(link, str) and link else None


def zenodo_pdf_link(record: dict[str, Any]) -> str | None:
    files = record.get("files")
    if not isinstance(files, list):
        return None
    for file_entry in files:
        if not isinstance(file_entry, dict):
            continue
        if not str(file_entry.get("key", "")).endswith(".pdf"):
            continue
        links = file_entry.get("links")
        if not isinstance(links, dict):
            return None
        # New Zenodo responses expose the content at `self`; keep `content` as the
        # alternate key used by older API-shaped fixtures without guessing a URL.
        for key in ("self", "content"):
            link = links.get(key)
            if isinstance(link, str) and link:
                return link
    return None


def classify_requested_zenodo_record(record: dict[str, Any],
                                     requested_id: str = ZENODO_RECORD) -> str:
    """Classify the requested record even when Zenodo redirects a concept request.

    Zenodo's API redirects a concept-record URL to the latest version record. The response
    alone therefore cannot say what the caller asked for; comparing the requested id with
    both `id`/`recid` and `conceptrecid` can.
    """
    record_id = _identifier(record.get("id") or record.get("recid"))
    concept_id = _identifier(record.get("conceptrecid"))
    if concept_id and requested_id == concept_id and requested_id != record_id:
        return "concept-record"
    if record_id and requested_id == record_id:
        return "version-record"
    if concept_id and requested_id == concept_id:
        return "concept-record"
    return "unknown"


def resolve_zenodo_latest(initial_record: dict[str, Any],
                          latest_record: dict[str, Any] | None,
                          requested_id: str = ZENODO_RECORD) -> tuple[dict[str, Any], list[str]]:
    """Resolve record type and latest version through Zenodo's own `links.latest` relation.

    The checker deliberately does not infer "latest" by sorting versions. That ordering is
    Zenodo's fact to publish; if the relation or resolved record is absent or belongs to a
    different concept record, the surface is incomplete rather than silently inspected.
    """
    latest_url = zenodo_latest_link(initial_record)
    initial_id = _identifier(initial_record.get("id") or initial_record.get("recid"))
    initial_concept = _identifier(initial_record.get("conceptrecid"))
    resolution: dict[str, Any] = {
        "requested_record_id": requested_id,
        "requested_record_type": classify_requested_zenodo_record(initial_record, requested_id),
        "initial_record_id": initial_id or None,
        "initial_version": _metadata_version(initial_record),
        "initial_doi": initial_record.get("doi"),
        "concept_record_id": initial_concept or None,
        "concept_doi": initial_record.get("conceptdoi"),
        "latest_url": latest_url,
        "latest_record_id": None,
        "latest_version": None,
        "latest_doi": None,
        "initial_record_is_latest": None,
        "latest_version_resolved": False,
    }
    findings: list[str] = []
    if resolution["requested_record_type"] == "unknown":
        findings.append("requested Zenodo id matches neither the record id nor concept id")
    if not latest_url:
        findings.append("record does not carry links.latest")
        return resolution, findings
    if latest_record is None:
        findings.append("latest-version record could not be fetched")
        return resolution, findings

    latest_id = _identifier(latest_record.get("id") or latest_record.get("recid"))
    latest_concept = _identifier(latest_record.get("conceptrecid"))
    resolution.update(
        latest_record_id=latest_id or None,
        latest_version=_metadata_version(latest_record),
        latest_doi=latest_record.get("doi"),
    )
    if not latest_id:
        findings.append("latest-version record has no id")
    if initial_concept and latest_concept and initial_concept != latest_concept:
        findings.append("latest-version record belongs to a different concept record")
    elif latest_concept and initial_concept and latest_concept == initial_concept and latest_id:
        resolution["latest_version_resolved"] = True
        resolution["initial_record_is_latest"] = initial_id == latest_id
    elif not latest_concept or not initial_concept:
        findings.append("concept record id is absent, so latest-version provenance is incomplete")
    return resolution, findings


def evaluate_hosted(*, zenodo_api: bytes | None, zenodo_pdf: bytes | None,
                    dataset_card: bytes | None, dataset_tree: bytes | None,
                    space_html: bytes | None,
                    zenodo_latest_api: bytes | None = None) -> dict[str, Any]:
    """Pure evaluation of fetched bytes, separated so tests never touch the network."""
    patterns = repo_validate.retracted_patterns((ROOT / "RETRACTED-PHRASES.txt").read_text())
    committed_md5 = committed_pdf_md5()
    result: dict[str, Any] = {
        "what_this_is": "Read-only check of external hosted copies against the in-tree corrections.",
        "passes": True,
        "surfaces": {},
    }

    zenodo: dict[str, Any] = {
        "url": ZENODO_API,
        "status": "pass",
        "findings": [],
        "committed_pdf_md5": committed_md5,
        "pdf_md5_equals_committed": None,
    }
    if zenodo_api is None:
        zenodo.update(status="unreachable", findings=["record API could not be fetched"])
    else:
        initial_record: dict[str, Any] | None = None
        latest_record: dict[str, Any] | None = None
        try:
            initial_record = json_object(zenodo_api, "Zenodo record")
        except (json.JSONDecodeError, TypeError, UnicodeDecodeError) as error:
            zenodo["status"] = "unparseable"
            zenodo["findings"].append(str(error))
        if initial_record is not None:
            if zenodo_latest_api is not None:
                try:
                    latest_record = json_object(zenodo_latest_api, "Zenodo latest record")
                except (json.JSONDecodeError, TypeError, UnicodeDecodeError) as error:
                    zenodo["status"] = "unparseable"
                    zenodo["findings"].append(str(error))
            resolution, resolution_findings = resolve_zenodo_latest(
                initial_record, latest_record)
            zenodo.update(resolution)
            zenodo["findings"].extend(resolution_findings)
            # Back-compatible top-level names: the inspected record is the resolved latest
            # version, never merely the possibly stale version named by ZENODO_RECORD.
            zenodo["record_id"] = resolution["latest_record_id"] or resolution["initial_record_id"]
            zenodo["concept_record_id"] = resolution["concept_record_id"]
            zenodo["version"] = resolution["latest_version"] or resolution["initial_version"]
            if not resolution["latest_version_resolved"] and zenodo["status"] == "pass":
                zenodo["status"] = "incomplete"

            if zenodo_pdf is None:
                if zenodo["status"] == "pass":
                    zenodo["status"] = "incomplete"
                zenodo["findings"].append("no PDF file could be fetched")
            else:
                hosted_md5 = md5_hex(zenodo_pdf)
                pdf_equals = hosted_md5 == committed_md5
                zenodo["pdf_md5"] = hosted_md5
                zenodo["pdf_md5_equals_committed"] = pdf_equals
                if not pdf_equals:
                    zenodo["status"] = "stale"
                    zenodo["findings"].append(
                        "hosted PDF MD5 does not match committed paper/cyclegraph.pdf")
                try:
                    hits = repo_validate.retracted_hits(pdf_text(zenodo_pdf), patterns)
                except RuntimeError as error:
                    zenodo["status"] = "unparseable"
                    zenodo["findings"].append(str(error))
                else:
                    if hits:
                        zenodo["status"] = "stale"
                        zenodo["findings"].extend(hits)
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
        missing = [part for part in EXPECTED_SPACE_PARTS if part not in html]
        if missing:
            space["status"] = "stale"
            space["findings"].extend(f"correction banner missing: {part}" for part in missing)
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
    latest_api: bytes | None = None
    pdf: bytes | None = None
    if api is not None:
        try:
            initial_record = json_object(api, "Zenodo record")
            latest_url = zenodo_latest_link(initial_record)
            if latest_url:
                latest_api = _optional(fetcher, latest_url, errors)
            else:
                errors.append("zenodo latest resolution: record does not carry links.latest")
            if latest_api is not None:
                latest_record = json_object(latest_api, "Zenodo latest record")
                link = zenodo_pdf_link(latest_record)
                if link:
                    pdf = _optional(fetcher, link, errors)
                else:
                    errors.append("zenodo pdf discovery: latest record has no PDF file link")
        except (json.JSONDecodeError, TypeError, UnicodeDecodeError) as error:
            errors.append(f"zenodo record resolution: {error}")
    return evaluate_hosted(
        zenodo_api=api,
        zenodo_pdf=pdf,
        dataset_card=_optional(fetcher, DATASET_RAW, errors),
        dataset_tree=_optional(fetcher, DATASET_TREE, errors),
        space_html=_optional(fetcher, SPACE_RAW, errors),
        zenodo_latest_api=latest_api,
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
