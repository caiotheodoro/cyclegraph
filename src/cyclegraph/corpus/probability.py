"""Lawful pre-corpus probability allocation and inclusion-weight provenance.

This module is a correction to the unresolved quota draw, not a relabelling of it. It treats
measurement as finite-population sampling only at the point where inclusion probabilities are
actually computable: eligible clips inside eligible workers. Arm A can satisfy that condition
when the registered size is large enough to give every eligible worker a base allocation.
Arm B cannot, and this module says so instead of inventing a design.

The functions are pure over manifest metadata. They never open video, labels, detections or
exposure values. Rows and sampled records may carry identifiers internally; the audit record
they produce is aggregate-only.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Final, Literal

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.models import MIN_CLIP_S

PROBABILITY_DESIGN_VERSION: Final[str] = "cyclegraph.probability_design/v1"
CANONICAL_JSON: Final[str] = "json:utf8:sort-keys:compact-separators"
ALLOCATION_SEED: Final[int] = 777


class InfeasibleProbabilityDesign(ValueError):
    """The requested draw cannot give the target frame positive inclusion probability."""


def canonical_json(value: object) -> str:
    """The canonical serialization every provenance hash names."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_canonical(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def stable_order(seed: int, *parts: object) -> int:
    """A deterministic non-secret ordering key. It orders ties; it is not encryption."""
    digest = hashlib.sha256("\x1f".join((str(seed), *(str(p) for p in parts))).encode()).digest()
    return int.from_bytes(digest[:8], "big")


@dataclass(frozen=True, slots=True)
class WorkerFrame:
    """Internal frame total for one composite worker. Never a public record."""

    factory_id: str
    worker_id: str
    n_eligible_clips: int
    rows: tuple[MetadataRow, ...]

    @property
    def key(self) -> str:
        return f"{self.factory_id}\x1f{self.worker_id}"


@dataclass(frozen=True, slots=True)
class WorkerAllocation:
    """Internal exact allocation and inclusion weight for one worker."""

    factory_id: str
    worker_id: str
    frame_clips: int
    allocated_clips: int

    @property
    def key(self) -> str:
        return f"{self.factory_id}\x1f{self.worker_id}"

    @property
    def inclusion_probability(self) -> float:
        return self.allocated_clips / self.frame_clips

    @property
    def design_weight(self) -> float:
        return self.frame_clips / self.allocated_clips

    @property
    def certainty(self) -> bool:
        return self.allocated_clips == self.frame_clips


@dataclass(frozen=True, slots=True)
class ProbabilityDrawRecord:
    """Internal sampled clip plus exact design provenance. Never written to `results/`."""

    row: MetadataRow
    inclusion_probability: float
    design_weight: float
    allocation_sha256: str
    frame_sha256: str
    seed: int
    algorithm_version: str


@dataclass(frozen=True, slots=True)
class ProbabilityAllocation:
    """The internal allocation. Public output is only `audit()`."""

    workers: tuple[WorkerAllocation, ...]
    total_clips: int
    seed: int
    frame_rows_sha256: str
    allocation_sha256: str
    algorithm_version: str

    def audit(self, *, arm: Literal["A", "B"], corpus_rev: str) -> dict[str, object]:
        """Aggregate-only allocation audit. Contains no composite key or per-worker count."""
        allocations = sorted(w.allocated_clips for w in self.workers)
        probs = [w.inclusion_probability for w in self.workers]
        certainty = sum(1 for w in self.workers if w.certainty)
        return {
            "schema": "cyclegraph.allocation_audit/v2",
            "arm": arm,
            "corpus_rev": corpus_rev,
            "algorithm_version": self.algorithm_version,
            "canonical_json": CANONICAL_JSON,
            "random_generator": "sha256-keyed deterministic clip permutation within worker",
            "seed": self.seed,
            "frame_rows_sha256": self.frame_rows_sha256,
            "allocation_sha256": self.allocation_sha256,
            "n_frame_workers": len(self.workers),
            "n_frame_clips": sum(w.frame_clips for w in self.workers),
            "n_sampled_clips": self.total_clips,
            "min_worker_allocation": min(allocations),
            "max_worker_allocation": max(allocations),
            "allocation_quantiles": {
                "p10": _quantile(allocations, 0.10),
                "p50": _quantile(allocations, 0.50),
                "p90": _quantile(allocations, 0.90),
            },
            "certainty_worker_share": certainty / len(self.workers),
            "zero_inclusion_probability_units": sum(1 for p in probs if p <= 0.0),
            "probabilities_computable": all(math.isfinite(p) and p > 0.0 for p in probs),
            "outcome_dependent_fields_used": False,
            "target": "all eligible clips belonging to eligible workers in the pinned frame",
            "status": "PASS" if all(p > 0.0 for p in probs) else "INFEASIBLE",
        }


def _quantile(values: Sequence[int], q: float) -> float:
    if not values:
        raise ValueError("a quantile over no allocations is not a result")
    ordered = sorted(values)
    pos = q * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return float(ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo))


def frame_workers(rows: Sequence[MetadataRow]) -> tuple[WorkerFrame, ...]:
    """Group eligible clips by composite worker, sorted independently of input order."""
    grouped: dict[tuple[str, str], list[MetadataRow]] = defaultdict(list)
    for row in rows:
        if row.duration_s >= MIN_CLIP_S:
            grouped[(row.factory_id, row.worker_id)].append(row)
    out: list[WorkerFrame] = []
    for (factory, worker), clips in sorted(grouped.items()):
        ordered = tuple(sorted(clips, key=lambda r: (r.clip_index, r.shard, r.byte_start)))
        out.append(WorkerFrame(factory, worker, len(ordered), ordered))
    return tuple(out)


def _frame_hash(rows: Sequence[MetadataRow]) -> str:
    material = [asdict(r) for r in sorted(
        rows, key=lambda r: (r.factory_id, r.worker_id, r.clip_index, r.shard, r.byte_start))]
    return sha256_canonical(material)


def base_allocation(frame: Sequence[WorkerFrame]) -> dict[str, int]:
    """One clip for a one-clip worker, otherwise two: positive worker coverage plus within-
    worker sampling information wherever the frame can supply it."""
    return {w.key: (1 if w.n_eligible_clips == 1 else 2) for w in frame}


def iterative_capped_largest_remainder(
    total_extra: int,
    residual_capacity: Mapping[str, int],
    *,
    seed: int,
) -> dict[str, int]:
    """Distribute `total_extra` proportionally under caps, exactly and reproducibly.

    After caps bind, the undistributed remainder is recomputed over the strata that still
    have capacity. Ties are broken by a seeded hash of the stratum name. The result sums to
    `total_extra` or the function raises; it never silently shortens the draw.
    """
    if total_extra < 0:
        raise ValueError("extra allocation is not negative")
    names = sorted(residual_capacity)
    if any(residual_capacity[n] < 0 for n in names):
        raise ValueError("residual capacity is not negative")
    if total_extra > sum(residual_capacity.values()):
        raise InfeasibleProbabilityDesign("the frame cannot hold the requested allocation")
    out = dict.fromkeys(names, 0)
    left = total_extra
    active = {n for n in names if residual_capacity[n] > 0}
    while left:
        if not active:
            raise InfeasibleProbabilityDesign("capped allocation exhausted frame capacity")
        cap_sum = sum(residual_capacity[n] - out[n] for n in active)
        quotas = {n: left * (residual_capacity[n] - out[n]) / cap_sum for n in active}
        give = {n: min(math.floor(q), residual_capacity[n] - out[n]) for n, q in quotas.items()}
        for n, amount in give.items():
            out[n] += amount
        left -= sum(give.values())
        if left == 0:
            break
        # Hamilton apportionment awards at most one remainder seat per active stratum in a
        # round. If caps skip a seat, the next loop recomputes the proportional allocation
        # over strata that still have room; it does not let one large stratum collect every
        # remainder merely because every recomputation leaves it first.
        remainder_order = sorted(
            active,
            key=lambda n: (
                -(quotas[n] - math.floor(quotas[n])),
                stable_order(seed, "allocation-tie", n),
                n,
            ),
        )
        progressed = False
        for n in remainder_order:
            if left == 0:
                break
            room = residual_capacity[n] - out[n]
            if room > 0 and give[n] == math.floor(quotas[n]):
                out[n] += 1
                left -= 1
                progressed = True
        active = {n for n in active if out[n] < residual_capacity[n]}
        if not progressed and left:
            raise InfeasibleProbabilityDesign("largest-remainder allocation made no progress")
    return out


def arm_a_allocation(
    rows: Sequence[MetadataRow], *, total_clips: int = 40_000, seed: int = ALLOCATION_SEED,
) -> ProbabilityAllocation:
    """Positive-probability allocation for every eligible worker, or a terminal refusal."""
    frame = frame_workers(rows)
    if not frame:
        raise InfeasibleProbabilityDesign("no eligible clips in the frame")
    base = base_allocation(frame)
    base_total = sum(base.values())
    if total_clips < base_total:
        raise InfeasibleProbabilityDesign(
            "registered size cannot give every eligible worker positive inclusion probability"
        )
    residual = {w.key: w.n_eligible_clips - base[w.key] for w in frame}
    extra = iterative_capped_largest_remainder(total_clips - base_total, residual, seed=seed)
    workers = tuple(
        WorkerAllocation(w.factory_id, w.worker_id, w.n_eligible_clips, base[w.key] + extra[w.key])
        for w in frame
    )
    frame_hash = _frame_hash(rows)
    material = {
        "schema": PROBABILITY_DESIGN_VERSION,
        "allocations": [
            {"key": w.key, "frame_clips": w.frame_clips, "allocated_clips": w.allocated_clips}
            for w in workers
        ],
    }
    return ProbabilityAllocation(
        workers=workers,
        total_clips=total_clips,
        seed=seed,
        frame_rows_sha256=frame_hash,
        allocation_sha256=sha256_canonical(material),
        algorithm_version=PROBABILITY_DESIGN_VERSION,
    )


def sample_arm_a(
    rows: Sequence[MetadataRow], *, total_clips: int = 40_000, seed: int = ALLOCATION_SEED,
) -> tuple[ProbabilityAllocation, tuple[ProbabilityDrawRecord, ...]]:
    """Draw clips inside the exact worker allocations.

    The per-worker permutation is deterministic under the seed, frame hash, allocation hash
    and composite key. Composite keys remain internal; callers may write only the audit or a
    private output path.
    """
    allocation = arm_a_allocation(rows, total_clips=total_clips, seed=seed)
    by_key = {w.key: w for w in frame_workers(rows)}
    out: list[ProbabilityDrawRecord] = []
    for alloc in allocation.workers:
        key = f"{alloc.factory_id}\x1f{alloc.worker_id}"
        clips = list(by_key[key].rows)
        keyed = sorted(
            clips,
            key=lambda r: stable_order(
                seed, "clip-draw", allocation.allocation_sha256,
                r.factory_id, r.worker_id, r.clip_index, r.shard, r.byte_start,
            ),
        )
        for row in keyed[: alloc.allocated_clips]:
            out.append(ProbabilityDrawRecord(
                row=row,
                inclusion_probability=alloc.inclusion_probability,
                design_weight=alloc.design_weight,
                allocation_sha256=allocation.allocation_sha256,
                frame_sha256=allocation.frame_rows_sha256,
                seed=seed,
                algorithm_version=allocation.algorithm_version,
            ))
    out.sort(key=lambda r: (r.row.factory_id, r.row.worker_id, r.row.clip_index))
    if len(out) != total_clips:
        raise AssertionError("the exact probability draw did not reach its fixed size")
    return allocation, tuple(out)


def arm_b_design_status() -> dict[str, object]:
    """The explicit negative feasibility state of the registered 200-clip arm."""
    return {
        "schema": "cyclegraph.arm_b_probability_status/v1",
        "status": "MEASURED_DRAW_ONLY",
        "finite_release_inverse_probability_inference": False,
        "reason": (
            "200 clips cannot give all frame workers positive inclusion probability without "
            "narrowing the target or increasing N"
        ),
        "h4_h5_status": "UNTESTED_ARM_B",
    }


def normalized_weights(records: Sequence[ProbabilityDrawRecord]) -> list[float]:
    """Normalize exact design weights within the analytic row."""
    if not records:
        raise ValueError("a weight vector over no clips is not a result")
    total = sum(r.design_weight for r in records)
    if total <= 0.0 or not math.isfinite(total):
        raise ValueError("inclusion weights must have a positive finite total")
    return [r.design_weight / total for r in records]


def weighted_quantile(values: Sequence[float], weights: Sequence[float], q: float) -> float:
    """Weighted inverse-CDF quantile used by allocation-aware descriptive rows."""
    if len(values) != len(weights) or not values:
        raise ValueError("weighted quantiles need equal non-empty values and weights")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q is in [0, 1]")
    pairs = sorted(zip(values, weights, strict=True), key=lambda x: x[0])
    total = sum(weights)
    if total <= 0.0:
        raise ValueError("weights must have a positive total")
    threshold = q * total
    cumulative = 0.0
    for value, weight in pairs:
        cumulative += weight
        if cumulative >= threshold:
            return value
    return pairs[-1][0]
