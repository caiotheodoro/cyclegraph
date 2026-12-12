#!/usr/bin/env python3
"""Draw the README figure from `results/flow_gain_seeds.json`. Standard library only.

    python3 scripts/make_readme_figure.py --out-dir SCRATCH   write both SVGs outside the protected tree
    python3 scripts/make_readme_figure.py --check             exit 1 if the committed SVGs are stale

    The protected default output directory is admitted only inside the isolated reproduction
    capability boundary; direct development writes use `--out-dir`.

The figure is the flow-gain sweep at one decode width: for each hand displacement, the mean
gain over the texture seeds with its lowest and highest seed, for Farneback and for
RAFT-small, and the depth ratio the artifact expects as the floor. It is rendered synthetics
and nothing else; no corpus frame is behind it (`docs/BENCHMARK_CARD.md`).

Farneback, the flow the pipeline uses, is drawn in the loud tone; RAFT-small, the rules and the
note are stepped down. The figure carries no heading: the README's caption names it.

Every number printed in the figure is a value of the result file, formatted with `repr` and
not rounded. Gain is a ratio, so the vertical scale runs from zero to one by definition; the
horizontal scale ends at the largest displacement in the file.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

from artifact_io import atomic_write_text  # noqa: E402
from protected_outputs import ProtectedOutputError, require_output_admission  # noqa: E402
SOURCE = ROOT / "results" / "flow_gain_seeds.json"
OUT = ROOT / "docs" / "assets"
WIDTH_KEY = "960"
# One ladder for both grounds: loud for Farneback, muted for RAFT-small and the secondary
# labels, mid for RAFT-small's seed range, rule for the two hairlines.
THEMES: dict[str, dict[str, str]] = {
    "light": {"loud": "#111111", "muted": "#666660", "mid": "#b9b8ab", "rule": "#d9d8cb"},
    "dark": {"loud": "#fffff5", "muted": "#9a9a90", "mid": "#4d5662", "rule": "#2f3742"},
}
# Two stroke weights and nothing else. Light strokes read heavier on a dark ground, so the
# dark file draws the heavy one a tenth thinner.
THIN = 2.0
HEAVY = {"light": 3.5, "dark": 3.2}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
W, H = 880, 382
SIZE = 23  # 10 px when the README shows the figure 390 px wide
LEFT, RIGHT, TOP, BOTTOM = 16.0, 864.0, 44.0, 288.0
AXIS_Y, NOTE_Y = 320.0, 366.0


def _points(arm: dict[str, Any]) -> list[tuple[float, float, float, float]]:
    """(displacement, mean, min, max) for each displacement of one arm."""
    return [(float(p["hand_displacement_px"]), float(p["mean"]), float(p["min"]), float(p["max"]))
            for p in arm["by_displacement"]]


def render(data: dict[str, Any], theme: str) -> str:
    c = THEMES[theme]
    farneback = data["farneback_by_width"][WIDTH_KEY]
    raft = data["raft"]["by_width"][WIDTH_KEY]
    floor = float(data["floor_ratio_expected"])
    heavy = HEAVY[theme]
    # (line colour, seed-range colour, seed-range weight, points). RAFT-small goes down first
    # and its range is the wide one, so Farneback's thin range still shows where they overlap.
    arms = [(c["muted"], c["mid"], heavy, _points(raft)),
            (c["loud"], c["loud"], THIN, _points(farneback))]
    lowest = min(p[0] for _, _, _, pts in arms for p in pts)
    highest = max(p[0] for _, _, _, pts in arms for p in pts)

    def x(displacement: float) -> float:
        return LEFT + displacement / highest * (RIGHT - LEFT)

    def y(gain: float) -> float:
        return BOTTOM - gain * (BOTTOM - TOP)

    def text(px: float, py: float, s: str, fill: str, anchor: str = "start") -> str:
        return (f'<text x="{px:.1f}" y="{py:.1f}" fill="{fill}" font-size="{SIZE}" '
                f'text-anchor="{anchor}">{s}</text>')

    frame = "x".join(repr(int(v)) for v in farneback["frame_size"])
    title = "Flow gain inside the hand box, synthetic renders"
    sub = (f"{frame}, mean and range over {int(farneback['n_seeds'])!r} texture seeds "
           f"({int(raft['n_seeds'])!r} for RAFT-small)")
    out = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" '
         f'font-family="{FONT}">'),
        (f"<title>{title}. {sub}. Gain against hand displacement between frames, from "
         f"{lowest!r} to {highest!r} px, with the depth ratio {floor!r} as a reference "
         "line.</title>"),
        (f'<path fill="none" stroke="{c["rule"]}" stroke-width="{THIN}" '
         f'd="M{LEFT:.1f} {y(1.0):.1f}H{RIGHT:.1f}M{LEFT:.1f} {y(0.0):.1f}H{RIGHT:.1f}"/>'),
        (f'<path fill="none" stroke="{c["muted"]}" stroke-width="{THIN}" stroke-dasharray="2 8" '
         f'stroke-linecap="round" d="M{LEFT:.1f} {y(floor):.1f}H{RIGHT:.1f}"/>'),
        # The three right-hand labels share the right edge of the plot.
        text(RIGHT, y(1.0) - 12, "the hand's true speed", c["muted"], "end"),
        text(RIGHT, y(floor) - 14, f"depth ratio {floor!r}", c["muted"], "end"),
    ]
    for colour, range_colour, stroke, pts in arms:
        line = " ".join(f"{x(d):.1f} {y(mean):.1f}" for d, mean, _, _ in pts)
        whiskers = "".join(f"M{x(d):.1f} {y(lo):.1f}V{y(hi):.1f}" for d, _, lo, hi in pts)
        out.append(f'<path fill="none" stroke="{range_colour}" stroke-width="{stroke}" '
                   f'stroke-linecap="round" d="{whiskers}"/>')
        out.append(f'<path fill="none" stroke="{colour}" stroke-width="{heavy}" '
                   f'stroke-linecap="round" stroke-linejoin="round" d="M{line}"/>')
        out += [f'<circle cx="{x(d):.1f}" cy="{y(mean):.1f}" r="4.5" fill="{colour}"/>'
                for d, mean, _, _ in pts]
    # Each arm is named beside its own fall: Farneback to the left of it, RAFT-small to the right.
    fall_f = _points(farneback)
    fall_r = _points(raft)
    first_low_f = next(p for p in fall_f if p[1] < 0.5)
    first_low_r = next(p for p in fall_r if p[1] < 0.5)
    before_f = fall_f[fall_f.index(first_low_f) - 1]
    out += [
        text(x(before_f[0]) - 14, y(0.36), "Farneback", c["loud"], "end"),
        text(x(first_low_r[0]) + 14, y(0.56), "RAFT-small", c["muted"]),
        text(LEFT, AXIS_Y, f"{lowest!r} px", c["muted"]),
        text((LEFT + RIGHT) / 2, AXIS_Y, "hand displacement between frames", c["muted"],
             "middle"),
        text(RIGHT, AXIS_Y, f"{highest!r} px", c["muted"], "end"),
        text(LEFT, NOTE_Y, sub, c["muted"]),
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="write nothing; fail if the SVGs are stale")
    parser.add_argument("--out-dir", default="docs/assets",
                        help="output directory; the protected default is admitted only inside "
                             "the isolated reproduction lanes")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    data: dict[str, Any] = json.loads(SOURCE.read_text())
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    stale: list[str] = []
    for theme in THEMES:
        path = out_dir / f"fig-flow-gain-{theme}.svg"
        svg = render(data, theme)
        if args.check:
            if not path.exists() or path.read_text() != svg:
                stale.append(path.name)
        else:
            try:
                admitted = require_output_admission(ROOT, path)
            except ProtectedOutputError as exc:
                print(f"REFUSING: {exc}", file=sys.stderr)
                return 2
            admitted.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(admitted, svg)
            try:
                display = path.relative_to(ROOT)
            except ValueError:
                display = path
            print(f"wrote {display}")
    if stale:
        print("stale: " + ", ".join(stale) + "; run python3 scripts/make_readme_figure.py")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
