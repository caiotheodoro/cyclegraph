"""Offline consistency rules for `results/external_figures.json`. No network or I/O."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

QUOTED_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def quote_contains_value(value: Any, quote: str) -> bool:
    """A registry figure value must be a value visibly carried by its exact quote."""
    try:
        want = Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return str(value) in quote
    return any(Decimal(match.group(0).replace(",", "")) == want
               for match in QUOTED_NUMBER.finditer(quote))


def consistency_findings(registry: dict[str, Any]) -> list[str]:
    """Flattened figures must be exact copies of one named commit-pinned source figure.

    `entry` and `source_figure` are linkage metadata added by the flattening. Every other
    field must deep-equal that source figure, and the source figure's value must be visibly
    present in its exact quote. Comparing only repository, commit and path would let the
    consumable value or quote drift while the provenance shell still looked correct.
    """
    entries = {entry.get("name"): entry for entry in registry.get("entries", [])}
    findings: list[str] = []
    for entry in registry.get("entries", []):
        for source_name, source in entry.get("figures", {}).items():
            if not quote_contains_value(source.get("value"), str(source.get("quote", ""))):
                findings.append(
                    f"{entry.get('name')}.{source_name}: value is not present in its quote")
    for name, figure in registry.get("figures", {}).items():
        entry = entries.get(figure.get("entry"))
        if entry is None:
            findings.append(f"{name}: unknown source entry {figure.get('entry')!r}")
            continue
        source_name = figure.get("source_figure")
        source = entry.get("figures", {}).get(source_name)
        if source is None:
            findings.append(
                f"{name}: unknown source figure {source_name!r} in {entry.get('name')}")
            continue
        flattened_copy = {key: value for key, value in figure.items()
                          if key not in {"entry", "source_figure"}}
        if flattened_copy != source:
            changed = sorted(set(flattened_copy) | set(source))
            mismatched = [key for key in changed
                          if flattened_copy.get(key) != source.get(key)]
            findings.append(
                f"{name}: flattened copy differs from {entry.get('name')}."
                f"{source_name} at {', '.join(mismatched)}")
        if not figure.get("line") or not figure.get("quote"):
            findings.append(f"{name}: line and quote are required")
    return findings
