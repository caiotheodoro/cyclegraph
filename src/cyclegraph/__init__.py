"""cyclegraph — a dataset vendor's quality metric read as an occupational-exposure metric.

`models` is `CONTRACTS.md` in code. The model symbols are loaded lazily so importing a pure
calculation submodule does not require the contract-model dependency.
"""

from __future__ import annotations

import importlib
from typing import Final

_MODEL_EXPORTS: Final[frozenset[str]] = frozenset({
    "CI95",
    "ClipRef",
    "DutyCycleEstimate",
    "ExertionSegment",
    "ExposureAggregate",
    "FrameSignal",
    "FrequencyEstimate",
    "HALScore",
    "HandSpeedEstimate",
    "MeasurementCard",
    "MeasurementClaim",
    "Record",
})

__all__ = sorted(_MODEL_EXPORTS)


def __getattr__(name: str) -> object:
    """Load contract models only when a caller asks for one of their symbols."""
    if name not in _MODEL_EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module("cyclegraph.models"), name)
    globals()[name] = value
    return value
