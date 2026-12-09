#!/usr/bin/env python3
"""Write the two negative-control verdicts, by the registered rules and nothing else.

`docs/PRE-REGISTRATION.md`, "Negative controls":

- **NC-f** holds when the factory minus EPIC-KITCHENS gap in median HAL on the speed path is
  at least 0.5.
- **NC-dc** holds when the factory minus Ego4D gap is at least 0.25 in median duty cycle and
  at least 1.0 in median HAL on the primary path.

The card and `score_hal.py --aggregate` read `results/nc_frequency.json` and
`results/nc_duty_cycle.json`; until this script nothing wrote them (`docs/DECISIONS.md`
D092). Each verdict needs two sides. The factory side is `results/factory_side.json`,
which `score_hal.py --aggregate` writes for a registered draw and for nothing else. A
control side is a file with the same fields, written by `scripts/score_control.py`
(under the key `side`) or by an equivalent run on Ego4D.

A verdict is written only when both sides exist, both are marked `registered`, both are on
`akkas-2015-speed-dc`, and both were labelled by the same source. Otherwise the file says
`UNTESTED` and why, which is what the card shows already; the reason is the new part. A
control side measured before the owner rules that its sample is the registered control
sample carries `registered: false` and cannot produce a verdict.

Order on a real run: `score_hal.py --aggregate` (writes the factory side; H3 is `UNTESTED`
because NC-dc has no verdict yet), then this, then `score_hal.py --aggregate` again.

No network, no model, no cost. Prints statuses only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.estimation.controls import (  # noqa: E402
    Side,
    nc_duty_cycle_record,
    nc_frequency_record,
)

from artifact_io import atomic_write_text  # noqa: E402


def read_side(path: Path) -> tuple[Side | None, str | None]:
    """A side, or None with why. A file that is there and malformed is an error, not an
    absence: it exits non-zero rather than being read as "not measured"."""
    if not path.exists():
        return None, None
    payload = json.loads(path.read_text())
    if isinstance(payload, dict) and isinstance(payload.get("side"), dict):
        payload = payload["side"]
    return Side.from_payload(payload), None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--factory", default="factory_side.json")
    parser.add_argument("--epic", default="epic_control_side.json")
    parser.add_argument("--ego4d", default="ego4d_control_side.json")
    args = parser.parse_args(argv)

    results = ROOT / args.results_dir
    try:
        factory, _ = read_side(results / args.factory)
        epic, _ = read_side(results / args.epic)
        ego4d, _ = read_side(results / args.ego4d)
    except (ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"REFUSING: a side record is malformed ({error}); nothing was written.",
              file=sys.stderr)
        return 2

    results.mkdir(parents=True, exist_ok=True)
    for name, record in (("nc_frequency.json", nc_frequency_record(factory, epic)),
                         ("nc_duty_cycle.json", nc_duty_cycle_record(factory, ego4d))):
        atomic_write_text(results / name, json.dumps(record, indent=2) + "\n")
        print(f"  {record['claim']}: {record['status']}  ({record['note']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
