"""H1 and H2 are conjunctions of their parts; this writes them from the parts' verdicts.

`docs/PRE-REGISTRATION.md` states H1 as two bounds and H2 as three, and a parent holds only if
every part does. That is a fact about the hypothesis and not a measurement, so it is derived
here rather than in `card/build.py` -- the card reads verdicts from `results/` and must not
compute any, or the artifact it generates would depend on logic that no measurement produced.

A parent whose parts are not all present is **UNTESTED**, never `HOLDS`: a conjunction over an
incomplete set is not satisfied, it is unevaluated. That is the same rule D052 and D053 arrived
at for gates over absent data.

**But a falsified part falsifies the parent, even with another part unmeasured.** The
pre-registration states H1 as "falsified if *either* bound is exceeded"; a hypothesis already
shown false is not reopened by a test nobody ran. Only `HOLDS` requires the full set.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from artifact_io import atomic_write_text  # noqa: E402

PARENTS: dict[str, tuple[str, ...]] = {
    "h1": ("h1a", "h1b"),
    "h2": ("h2a", "h2b", "h2c"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", default="results/pilot")
    args = parser.parse_args(argv)
    out_dir = ROOT / args.dir

    for parent, parts in PARENTS.items():
        statuses: dict[str, str] = {}
        for part in parts:
            path = out_dir / f"{part}.json"
            if path.exists():
                statuses[part] = str(json.loads(path.read_text()).get("status", "UNTESTED"))
            else:
                statuses[part] = "UNTESTED"
        # FAILED wins over UNTESTED. `docs/PRE-REGISTRATION.md` states H1 as "falsified if
        # **either** bound is exceeded", so one falsified part falsifies the conjunction
        # whatever the others are: a hypothesis already shown false is not made open again by
        # a second test nobody ran. Only HOLDS needs every part present.
        #
        # Fixed before H1b's result was known, deliberately. Adjusting a verdict rule after
        # seeing the number it governs is the move this project exists to refuse (D067).
        if any(s == "FAILED" for s in statuses.values()):
            status = "FAILED"
        elif all(s == "HOLDS" for s in statuses.values()):
            status = "HOLDS"
        else:
            status = "UNTESTED"
        atomic_write_text(out_dir / f"{parent}.json", json.dumps({
            "claim": parent.upper(), "status": status, "parts": statuses,
            "note": ("a conjunction: the parent holds only if every part does, and is UNTESTED "
                     "while any part is, because a conjunction over an incomplete set is "
                     "unevaluated rather than satisfied"),
        }, indent=2) + "\n")
        print(f"  {parent.upper()}: {status}  from {statuses}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
