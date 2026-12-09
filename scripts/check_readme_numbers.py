"""Check every printed README number against the artifact pin named for it.

The scanner is deliberately small and inspectable: it reports numbers outside code fences,
link targets, HTML markup, decision/hypothesis identifiers, versions, ISO dates, DOIs and
backticked path:line citations. It does not know which numbers are flattering; every remaining
printed number must have a pin in `README-NUMBERS.json`, and the pinned source must agree at
the README's printed precision.
"""

from __future__ import annotations

import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "README-NUMBERS.json"
README = ROOT / "README.md"

NUMBER = re.compile(
    r"(?<![\w./#:-])\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|"
    r"(?<![\w./#:-])\d+(?:\.\d+)?%?"
)
SKIP = [re.compile(pattern) for pattern in (
    r"\bD\d{3}\b",
    r"\b[RHAWSE]\d+[a-z]?\b",
    r"\bNC-[a-z]+\b",
    r"\bv\d+(?:\.\d+)+\b",
    r"\b(?:Python|tectonic|CC BY)\s+\d+(?:\.\d+)+\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"10\.\d{4,}/\S+",
    r"`[^`]*:\d+(?:-\d+)?`",
    r"https?://\S+",
)]

HTML_TAG = re.compile(r"<[^>]+>")
MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _numeric(text: str) -> Decimal:
    return Decimal(text.replace(",", "").rstrip("%"))


def same(pinned: object, printed: str) -> bool:
    """Compare numerically at the precision at which the README prints."""
    try:
        want = Decimal(str(pinned).replace(",", ""))
        got = _numeric(printed)
    except (InvalidOperation, ValueError):
        return str(pinned) == printed
    if "." in printed:
        quantum = Decimal(1).scaleb(-len(printed.rstrip("%").split(".", 1)[1]))
    else:
        quantum = Decimal(1)
    return want.quantize(quantum) == got.quantize(quantum)


def _skip_spans(line: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for pattern in SKIP:
        spans.extend((match.start(), match.end()) for match in pattern.finditer(line))
    return spans


def _inside(spans: list[tuple[int, int]], index: int) -> bool:
    return any(start <= index < end for start, end in spans)


def printed_numbers(text: str) -> list[tuple[int, str, str]]:
    """(line number, visible line, number) outside fences, link targets and skip forms."""
    out: list[tuple[int, str, str]] = []
    fenced = False
    for lineno, original in enumerate(text.splitlines(), 1):
        if original.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = MARKDOWN_LINK.sub(lambda match: match.group(1), original)
        line = HTML_TAG.sub(" ", line)
        spans = _skip_spans(line)
        for match in NUMBER.finditer(line):
            if not _inside(spans, match.start()):
                out.append((lineno, line, match.group(0)))
    return out


def json_pointer(obj: Any, pointer: str) -> Any:
    """Resolve an RFC-6901 JSON pointer."""
    if pointer == "":
        return obj
    if not pointer.startswith("/"):
        raise KeyError(pointer)
    cur = obj
    for raw in pointer.lstrip("/").split("/"):
        part = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            cur = cur[part]
        else:
            raise KeyError(pointer)
    return cur


def macro_value(text: str, name: str) -> str:
    pattern = re.compile(r"\\newcommand\{\\" + re.escape(name) + r"\}\{([^{}]+)\}")
    match = pattern.search(text)
    if not match:
        raise KeyError(name)
    return match.group(1)


def source_value(source: dict[str, Any], *, root: Path = ROOT) -> Any:
    path = root / str(source["file"])
    kind = str(source.get("kind", "json-pointer"))
    if kind == "json-pointer":
        return json_pointer(json.loads(path.read_text()), str(source["pointer"]))
    if kind == "latex-macro":
        return macro_value(path.read_text(), str(source["macro"])).strip()
    if kind == "literal":
        literal = str(source["literal"])
        text = path.read_text()
        if literal not in text:
            raise KeyError(f"{literal!r} not in {source['file']}")
        return source.get("value", literal)
    if kind == "external-figure":
        data = json.loads(path.read_text())
        figures = data.get("figures", {})
        record = figures[str(source["figure"])]
        return record["value"]
    raise KeyError(f"unknown source kind {kind!r}")


def source_equals(pin: dict[str, Any], printed: str, *, root: Path = ROOT) -> bool:
    try:
        value = source_value(pin["source"], root=root)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        return False
    return same(value, printed)


def pins() -> list[dict[str, Any]]:
    data = json.loads(REGISTRY.read_text())
    if "pins" in data:
        return list(data["pins"])
    # Backward compatibility with the first, incomplete registry shape. New pins use the
    # issue's `context`/`value`/`source` shape; this converter keeps old entries checkable.
    converted = []
    for entry in data.get("numbers", []):
        pointer = "/" + str(entry["jsonpath"]).replace(".", "/")
        converted.append({
            "id": entry["id"],
            "context": entry["readme_text"],
            "value": str(entry["expected"]),
            "source": {"kind": "json-pointer", "file": entry["source_path"], "pointer": pointer},
        })
    return converted


def check(text: str | None = None, *, root: Path = ROOT) -> list[str]:
    readme = README.read_text() if text is None else text
    all_pins = pins()
    errors: list[str] = []
    ids: set[str] = set()
    for pin in all_pins:
        pid = str(pin.get("id", pin.get("context")))
        if pid in ids:
            errors.append(f"{pid}: duplicate pin id")
        ids.add(pid)
        if str(pin.get("context", "")) not in readme:
            errors.append(f"{pid}: pin context not found in README")
        try:
            source_value(pin["source"], root=root)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
            errors.append(f"{pid}: source does not resolve: {error}")

    for lineno, line, num in printed_numbers(readme):
        matches = [pin for pin in all_pins
                   if str(pin.get("context", "")) in line and same(pin.get("value"), num)]
        if not matches:
            errors.append(f"README.md:{lineno}: {num} has no pin")
            continue
        pin = matches[0]
        if not source_equals(pin, num, root=root):
            errors.append(f"README.md:{lineno}: {num} != {pin['source']}")
    return errors


def main() -> int:
    errors = check()
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("readme-numbers: every printed README number is pinned and matches its source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
