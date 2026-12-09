"""Reproduce the synthetic flow-gain headline exactly, or fail.

This is deliberately not part of `make validate`: validation is offline and torch-free, while
the RAFT arm is part of the published comparison and must be measured again. The driver uses
no carry-over RAFT path. A partial `--raft-seeds 0` run is useful for development, but it is
not reproduction of the headline and is never accepted here.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTECTED = (
    "results/flow_gain_seeds.json",
    "results/flow_gain_seed_intervals.json",
    "docs/assets/fig-flow-gain-light.svg",
    "docs/assets/fig-flow-gain-dark.svg",
)


def run(argv: list[str]) -> None:
    print("+ " + " ".join(argv), flush=True)
    subprocess.run(argv, cwd=ROOT, check=True)


def git_diff_quiet(*paths: str) -> bool:
    return subprocess.run(
        ["git", "diff", "--quiet", "--", *paths], cwd=ROOT, check=False,
    ).returncode == 0


def main() -> int:
    if not git_diff_quiet(*PROTECTED):
        print("REFUSING: a protected headline artifact is dirty before reproduction; "
              "commit or restore it first.", file=sys.stderr)
        return 2
    try:
        import torch  # noqa: F401
    except ImportError:
        print("REFUSING: torch is not importable. Install the `flow` extra; a missing RAFT "
              "runtime cannot masquerade as reproduction through the carry-over path.",
              file=sys.stderr)
        return 2

    py = sys.executable
    run([py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10"])
    run([py, "scripts/summarise_seed_intervals.py"])
    run([py, "scripts/make_readme_figure.py"])
    run([py, "scripts/export_paper_tables.py", "--check"])
    run([py, "scripts/export_zenodo_metadata.py", "--check"])

    diff = subprocess.run(["git", "diff", "--exit-code", "--", *PROTECTED],
                          cwd=ROOT, check=False)
    if diff.returncode:
        print("REFUSING: reproduction changed a protected headline artifact.", file=sys.stderr)
        return diff.returncode
    print("reproduce: protected headline artifacts reproduced exactly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
