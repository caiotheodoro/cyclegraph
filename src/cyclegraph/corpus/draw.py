"""The seeded stratified main draw: which clips a registered arm measures.

`docs/PRE-REGISTRATION.md` fixes three things about the main draw and nothing else: it is
"stratified over factories then workers within factory", its size is **40,000 clips** (Arm A)
or **200 clips** (Arm B), and "every draw and every bootstrap is seeded, and the seed is
recorded on the record". Until `docs/DECISIONS.md` D088 no code drew it, so neither arm could
run whatever was paid for.

**The allocation is not registered, and this module does not choose it.** "Stratified over
factories then workers" says what the strata are and not how many clips each receives. Equal
allocation and allocation proportional to what a site recorded are both readings of that
sentence, and they give different H4 and H5 verdicts on the same corpus, because both
statistics move with workers per factory and clips per worker. So both stages take the rule as
a required argument with no default, and the rule is written on the record. Picking one is the
owner's decision and belongs in `docs/DECISIONS.md` before a paid draw.

**Pure, and reads no pixel.** The input is manifest rows, which come from 512-byte tar headers
and the release's own sidecars (`corpus/manifest.py`). The draw, its D019 floor check and the
sample count that prices it are all computed before any shard is opened.

**Deterministic under the seed, and independent of input order.** Every random choice is made
by a generator keyed on the seed and the name of the stratum it is made in, over sorted
candidates, so the same manifest in a different order draws the same clips.

**Grouping keys stay inside.** `DrawSummary` carries corpus-level counts and the two dominance
shares D019 needs. It has no field for a per-factory or per-worker count.
"""

from __future__ import annotations

import hashlib
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.corpus.sampling import n_samples
from cyclegraph.models import K_FACTORIES_FLOOR, K_WORKERS_FLOOR, MAX_FACTORY_SHARE, MIN_CLIP_S

Allocation = Literal["equal", "proportional"]
ALLOCATIONS: Final[tuple[Allocation, ...]] = ("equal", "proportional")

REGISTERED_N: Final[Mapping[int, Literal["A", "B"]]] = {40_000: "A", 200: "B"}
"""The two draw sizes `docs/PRE-REGISTRATION.md` fixes, and the arm each one is. Any other N
is not a registered draw, and nothing built from one may be called the corpus."""

DRAW_SEED: Final[int] = 777
"""The repository's one seed (`estimation/bootstrap.py` uses the same). A draw may be made
under another, and the record says which."""


def _rng(seed: int, *scope: str) -> random.Random:
    """A generator for one stratum. Keyed on names, not on iteration order."""
    digest = hashlib.sha256("\x1f".join((str(seed), *scope)).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def allocate(total: int, capacity: Mapping[str, int], rule: Allocation,
             rng: random.Random) -> dict[str, int]:
    """Split `total` across strata, never above a stratum's capacity.

    `equal` fills every stratum to the same level and passes what a small stratum cannot hold
    to the others. `proportional` gives each its share of capacity by largest remainder. Where
    a remainder has to be broken, the seeded generator breaks it, over names in sorted order.
    """
    if rule not in ALLOCATIONS:
        raise ValueError(f"unknown allocation {rule!r}; it is one of {ALLOCATIONS}")
    if total < 0:
        raise ValueError("an allocation is not negative")
    if total > sum(capacity.values()):
        # No count in the message. What the strata hold is a per-site figure when the
        # manifest is one site's, and this text reaches stderr (D089).
        raise ValueError(
            "asked for more than the strata hold; a draw is without replacement and is "
            "not padded"
        )
    names = sorted(capacity)
    out = dict.fromkeys(names, 0)
    if rule == "proportional":
        whole = sum(capacity.values())
        if whole == 0:
            return out
        # Integer arithmetic: a float quota that should be an exact integer can land a hair
        # under it and take a remainder slot it has no claim to.
        for name in names:
            out[name] = total * capacity[name] // whole
        left = total - sum(out.values())
        by_remainder = sorted(
            names, key=lambda n: (-(total * capacity[n] % whole), rng.random(), n))
        for name in by_remainder[:left]:
            out[name] += 1
        return out

    left = total
    while left > 0:
        open_names = [n for n in names if out[n] < capacity[n]]
        share = left // len(open_names)
        if share == 0:
            for name in rng.sample(open_names, left):
                out[name] += 1
            return out
        for name in open_names:
            give = min(share, capacity[name] - out[name])
            out[name] += give
            left -= give
    return out


@dataclass(frozen=True, slots=True)
class DrawSummary:
    """What may be said about a draw without a grouping key. Corpus-level only."""

    n_target: int
    n_drawn: int
    arm: Literal["A", "B"] | None
    seed: int
    factory_allocation: Allocation
    worker_allocation: Allocation
    n_eligible: int
    n_excluded_too_short: int
    n_factories: int
    n_workers: int
    max_factory_share_workers: float
    max_factory_share_clips: float
    drawn_duration_s: float
    planned_samples: int
    """Instants the 4 Hz plan reads over the drawn clips. Frames decoded are twice this (each
    sample is a pair); frames labelled and detected are this. It is the multiplier every
    per-frame rate in `docs/BLOCKED.md` needs, known before anything is paid for."""

    @property
    def registered(self) -> bool:
        return self.arm is not None

    @property
    def floor_failures(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.n_factories < K_FACTORIES_FLOOR:
            out.append(f"factories below the floor of {K_FACTORIES_FLOOR}")
        if self.n_workers < K_WORKERS_FLOOR:
            out.append(f"workers below the floor of {K_WORKERS_FLOOR}")
        if self.max_factory_share_workers > MAX_FACTORY_SHARE:
            out.append(f"one factory holds more than {MAX_FACTORY_SHARE:.0%} of workers")
        if self.max_factory_share_clips > MAX_FACTORY_SHARE:
            out.append(f"one factory holds more than {MAX_FACTORY_SHARE:.0%} of clips")
        return tuple(out)

    @property
    def clears_floor(self) -> bool:
        """D019 at corpus level, from the manifest alone. A draw that fails this would be
        measured, paid for, and then suppressed."""
        return not self.floor_failures


@dataclass(frozen=True, slots=True)
class Draw:
    rows: tuple[MetadataRow, ...]
    summary: DrawSummary


def _row_key(row: MetadataRow) -> tuple[str, str, int]:
    return (row.factory_id, row.worker_id, row.clip_index)


def stratified_draw(
    rows: Sequence[MetadataRow],
    *,
    n: int,
    seed: int,
    factory_allocation: Allocation,
    worker_allocation: Allocation,
) -> Draw:
    """Draw `n` clips: across factories, then across workers within each, then at random
    within a worker. Clips under the rubric's 60 s floor are excluded first and counted.

    Refuses rather than returning fewer than `n`: "the analysis stops at the pre-registered N"
    and a short draw is a different N.
    """
    if n <= 0:
        raise ValueError("a draw has a positive size")
    keys = [_row_key(r) for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate clip in the manifest; a draw over it could take one twice")
    eligible = sorted((r for r in rows if r.duration_s >= MIN_CLIP_S), key=_row_key)
    if n > len(eligible):
        # The eligible count is not in the message. This check runs before the D019 floor
        # check can, so on a one-factory manifest the count would be a per-factory figure on
        # stderr, which is what D018 and D088 item 4 forbid (D089).
        raise ValueError(
            f"asked for {n} clips and fewer are eligible; the draw is not padded and not "
            "shortened"
        )
    by_worker: dict[str, dict[str, list[MetadataRow]]] = defaultdict(lambda: defaultdict(list))
    for row in eligible:
        by_worker[row.factory_id][row.worker_id].append(row)

    per_factory = allocate(
        n, {f: sum(len(c) for c in workers.values()) for f, workers in by_worker.items()},
        factory_allocation, _rng(seed, "factories"))
    drawn: list[MetadataRow] = []
    for factory in sorted(by_worker):
        workers = by_worker[factory]
        per_worker = allocate(
            per_factory[factory], {w: len(c) for w, c in workers.items()},
            worker_allocation, _rng(seed, "workers", factory))
        for worker in sorted(workers):
            take = per_worker[worker]
            if take:
                drawn.extend(_rng(seed, "clips", factory, worker).sample(workers[worker], take))
    drawn.sort(key=_row_key)
    assert len(drawn) == n

    clips_by_factory: dict[str, int] = defaultdict(int)
    workers_by_factory: dict[str, set[str]] = defaultdict(set)
    for row in drawn:
        clips_by_factory[row.factory_id] += 1
        workers_by_factory[row.factory_id].add(row.worker_id)
    n_workers = sum(len(w) for w in workers_by_factory.values())
    return Draw(
        rows=tuple(drawn),
        summary=DrawSummary(
            n_target=n, n_drawn=len(drawn), arm=REGISTERED_N.get(n), seed=seed,
            factory_allocation=factory_allocation, worker_allocation=worker_allocation,
            n_eligible=len(eligible), n_excluded_too_short=len(rows) - len(eligible),
            n_factories=len(clips_by_factory), n_workers=n_workers,
            max_factory_share_workers=max(len(w) for w in workers_by_factory.values()) / n_workers,
            max_factory_share_clips=max(clips_by_factory.values()) / len(drawn),
            drawn_duration_s=sum(r.duration_s for r in drawn),
            planned_samples=sum(n_samples(r.duration_s) for r in drawn),
        ),
    )
