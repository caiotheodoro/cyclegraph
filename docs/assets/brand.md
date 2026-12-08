# Brand

A chronocyclegraph is a long exposure of a hand carrying a blinking light. The trail comes out
as dashes: each dash is "on", each gap is "off". That rhythm is duty cycle.

## Palette

| Role | Light ground `#ffffff` | Dark ground `#0d1117` |
|---|---|---|
| Loud: the hero's trail, its `duty cycle` label, Farneback | `#111111` | `#fffff5` |
| Muted: the hero's other two labels, RAFT-small, figure labels | `#666660` | `#9a9a90` |
| Mid, rule: RAFT-small's seed range; unfilled line, hairlines | `#b9b8ab`, `#d9d8cb` | `#4d5662`, `#2f3742` |
| Lime: the mark; in the hero only the filled share | `#7c9400` (3.45:1) | hero `#a3c930` (9.87:1), mark `#c6f135` |

## Mark

`docs/assets/mark-light.svg`, `docs/assets/mark-dark.svg`. Six dashes along one curve that loops
once and crosses itself. No letters. In one colour, fill the path with ink.

- The curve has unit speed and heading `2*pi*(u - 0.9*sin(2*pi*u)/(2*pi))` for `u` from 0 to 1,
  so it turns slowly on the way in and out and fastest over the top. It is then sheared forward
  by half its height and scaled so its length is about 330 on a 122 by 87.8 canvas.
- Dashes cover these fractions of the length: 0.03 to 0.175, 0.25 to 0.385, 0.42 to 0.53,
  0.565 to 0.68, 0.715 to 0.855 and 0.89 to 1. The first gap sits on the crossing.
- Each dash is 13.5 wide with a round end where the light comes on and narrows in a straight
  line to half that where it fades, so the point leads.

## Hero

`docs/assets/hero-light.svg`, `docs/assets/hero-dark.svg`, 880 by 241, static, no build step. Left:
the mark's loop at 1.773 times its size, 18 wide (a tenth thinner in the dark file). Right: its
six dashes unrolled on a straight line as long as the loop's drawn length, so each dash and gap
keeps its length. Under it the same six, pushed together in lime on a line with the same two ends:
the filled share is the duty cycle. Labels sit above what they name, in outlined Satoshi Medium.

## Figure

`scripts/make_readme_figure.py` reads `results/flow_gain_seeds.json` and writes both
`fig-flow-gain` files on the same ladder, with no lime. Every number it prints is a value of
that file. `--check` fails when the files are stale.
