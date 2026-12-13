"""The flow-gain sweep repeated over texture seeds, so every gain has a spread beside it.

`results/flow_gain_by_resolution.json` and its siblings are one seed (11), and `AGENTS.md`
rule 2 / the home repo's rule 3 forbid quoting a single-run number where a spread is
computable. The only thing a seed changes here is the texture the scene is rendered from; the
geometry, lens, depths and displacements are fixed. So the spread is the texture's, and it is
the only spread this synthetic has. It says nothing about real factory video.

Three arms, all at the clip's own frame interval (1/30 s; the interval only rescales mm/s and
leaves displacement and gain untouched):

  grid     the published nine translations, Farneback, four decode widths
  fine     a fine grid across the Farneback knee at 960x540, to place the knee
  raft     RAFT-small at 960x540 on the published nine translations (needs torch; CPU)

Writes `results/flow_gain_seeds.json` inside the isolated reproduction capability boundary;
direct use must choose a non-protected `--out` path because that default is immutable reference
evidence in the real tree. No corpus, no token, no GPU. The default exact-probe
path is the byte-reproduction/provenance path. `--semantic-probe-diagnostics` is only for the
independent semantic replication driver: numerical probe output-hash mismatches become visible
provenance while every runtime, fixed-input, shape, byte-length and pre/post stability control
remains fail-closed; output from that mode is never byte-reproduction evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402
from protected_outputs import ProtectedOutputError, require_output_admission  # noqa: E402
from canonical_numeric_probes import (  # noqa: E402
    diagnostic_non_torch_probes,
    diagnostic_torch_probes,
    verify_non_torch_probes,
    verify_torch_probes,
)
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_OPENCV_THREADS,
    CANONICAL_TORCH_THREADS,
    canonical_container_mismatches,
    canonical_cpu_mismatches,
    canonical_env_mismatches,
    provenance as canonical_provenance,
)

import cv2  # noqa: E402

from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.gain import (  # noqa: E402
    SEED,
    TRANSLATIONS_M,
    curve_from_rows,
    sweep,
)
from cyclegraph.signal.synthetic import (  # noqa: E402
    BACKGROUND_DISTANCE_M,
    HAND_DISTANCE_M,
)

PAIR_INTERVAL_S = 1.0 / 30.0
WIDTHS = (480, 960, 1440, 1920)
# 0.020 m is the last published translation with gain above the knee at 960x540 and 0.030 m the
# first below it, so the fine grid covers the span between them.
FINE_M = tuple(round(0.020 + 0.001 * i, 4) for i in range(0, 11))
FLOOR_RATIO = HAND_DISTANCE_M / BACKGROUND_DISTANCE_M


def _spread(values: list[float]) -> dict[str, float]:
    return {
        "mean": round(statistics.fmean(values), 4),
        "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def _half_crossing_px(displacements: list[float], gains: list[float | None]) -> float | None:
    """Displacement where gain first falls through 0.5, linearly interpolated between the two
    grid points either side. None if gain never starts above 0.5 or never falls through it."""
    for (d0, g0), (d1, g1) in zip(zip(displacements, gains), zip(displacements[1:], gains[1:])):
        if g0 is None or g1 is None:
            continue
        if g0 >= 0.5 > g1:
            return round(d0 + (g0 - 0.5) * (d1 - d0) / (g0 - g1), 3)
    return None


def _arm(estimator: Any, width: int, translations: tuple[float, ...],
         seeds: list[int]) -> dict[str, Any]:
    per_seed: list[dict[str, Any]] = []
    for seed in seeds:
        scale = sweep(width, estimator, PAIR_INTERVAL_S, translations_m=translations, seed=seed)
        curve = curve_from_rows(scale["rows"], FLOOR_RATIO)
        per_seed.append({
            "seed": seed,
            "gains": [r["gain"] for r in scale["rows"]],
            "knee_px": curve.knee_px,
            "collapse_px": curve.collapse_px,
            "half_crossing_px": _half_crossing_px(
                [r["hand_displacement_px"] for r in scale["rows"]],
                [r["gain"] for r in scale["rows"]]),
            "floor_gain": None if curve.floor_gain is None else round(curve.floor_gain, 4),
        })
    displacements = [r["hand_displacement_px"] for r in scale["rows"]]
    columns = []
    for i, d in enumerate(displacements):
        gains = [s["gains"][i] for s in per_seed]
        columns.append({"hand_displacement_px": d, "translation_m": translations[i],
                        **_spread(gains)})
    knees = [s["knee_px"] for s in per_seed if s["knee_px"] is not None]
    floors = [s["floor_gain"] for s in per_seed if s["floor_gain"] is not None]
    halves = [s["half_crossing_px"] for s in per_seed if s["half_crossing_px"] is not None]
    return {
        "frame_size": scale["frame_size"],
        "hand_box_width_px": scale["hand_box_width_px"],
        "n_seeds": len(seeds),
        "by_displacement": columns,
        "knee_px": {"n_with_knee": len(knees), **(_spread(knees) if knees else {})},
        "half_crossing_px": {"n_with_crossing": len(halves),
                             **(_spread(halves) if halves else {})},
        "floor_gain": {"n_with_floor": len(floors), **(_spread(floors) if floors else {})},
        "per_seed": per_seed,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _raft_provenance(torch_mod: Any, weights: Any) -> dict[str, object]:
    """The exact runtime and checkpoint bytes behind the measured RAFT arm.

    The model constructor may download the checkpoint, so the hash is taken only after
    construction and from torch's own cache path. A missing checkpoint is an error rather
    than a silent empty provenance field.
    """
    filename = str(weights.url).rsplit("/", 1)[-1]
    checkpoint = Path(torch_mod.hub.get_dir()) / "checkpoints" / filename
    if not checkpoint.exists():
        raise RuntimeError(f"RAFT checkpoint missing after model construction: {checkpoint}")
    return {
        "torch_version": str(torch_mod.__version__),
        "weights_sha256": _sha256(checkpoint),
        "torch_num_threads": torch_mod.get_num_threads(),
        "torch_num_interop_threads": torch_mod.get_num_interop_threads(),
        "torch_deterministic_algorithms": torch_mod.are_deterministic_algorithms_enabled(),
    }


def _load_raft_cpu(*, semantic_probe_diagnostics: bool = False) -> tuple[Any, dict[str, object]]:
    import torch
    from bench_flow import RaftFlow
    from torchvision.models.optical_flow import Raft_Small_Weights, raft_small

    torch.set_num_threads(CANONICAL_TORCH_THREADS)
    torch.set_num_interop_threads(CANONICAL_TORCH_THREADS)
    torch.use_deterministic_algorithms(True)
    capability = str(torch._C._get_cpu_capability())
    if (torch.get_num_threads() != CANONICAL_TORCH_THREADS
            or torch.get_num_interop_threads() != CANONICAL_TORCH_THREADS
            or not torch.are_deterministic_algorithms_enabled()
            or capability != "DEFAULT"):
        raise RuntimeError(
            "the measurement requires the canonical torch CPU runtime; "
            f"threads={torch.get_num_threads()}/{torch.get_num_interop_threads()}, "
            f"deterministic={torch.are_deterministic_algorithms_enabled()}, "
            f"capability={capability!r}")
    if semantic_probe_diagnostics:
        torch_probe_manifest, _ = diagnostic_torch_probes(torch, ROOT)
    else:
        torch_probe_manifest = verify_torch_probes(torch, ROOT)
    torch.manual_seed(0)
    weights = Raft_Small_Weights.DEFAULT
    model = raft_small(weights=weights).eval()
    provenance = _raft_provenance(torch, weights)
    provenance["numeric_probe_torch"] = torch_probe_manifest
    return RaftFlow(model, "cpu", torch), provenance


def _carry_over_raft(payload: dict[str, Any], out: Path) -> int:
    """Keep the `raft` arm already in `out` when this run did not measure one.

    `--raft-seeds 0` is the torch-free path the README gives, and before this it rewrote the
    file without the `raft` key, after which `scripts/export_paper_tables.py --check` died on
    a `KeyError`. A skipped arm is not a deleted arm. Returns the number of seeds kept.
    """
    if "raft" in payload or not out.exists():
        return 0
    try:
        previous = json.loads(out.read_text()).get("raft")
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not isinstance(previous, dict):
        return 0
    payload["raft"] = previous
    return len(previous.get("seeds", []))


def _require_canonical_numeric_runtime(*, semantic_probe_diagnostics: bool = False) -> dict[str, object]:
    mismatches = canonical_env_mismatches(os.environ)
    mismatches.extend(canonical_container_mismatches())
    mismatches.extend(canonical_cpu_mismatches())
    if mismatches:
        raise RuntimeError(
            "the measurement requires the canonical numeric runtime; "
            + "; ".join(mismatches))
    cv2.setNumThreads(CANONICAL_OPENCV_THREADS)
    if cv2.getNumThreads() != CANONICAL_OPENCV_THREADS:
        raise RuntimeError(
            "the measurement requires one OpenCV thread; "
            f"readback is {cv2.getNumThreads()}")
    if semantic_probe_diagnostics:
        manifest, _ = diagnostic_non_torch_probes(ROOT)
        return manifest
    return verify_non_torch_probes(ROOT)


def _torch_preflight(*, semantic_probe_diagnostics: bool = False) -> None:
    """Verify the canonical torch probes in a separate process before any expensive work.

    Torch verification must not wait for RAFT weight loading: the pre-D119 ordering spent the
    whole Farneback sweep before the probe inside the loader refused. A separate process keeps
    the torch import's MKL/oneDNN/OpenMP library state out of the measurement process until the
    loader genuinely needs it. No RAFT weights are downloaded here.
    """
    preflight = ROOT / "scripts" / "preflight_torch_numeric_probe.py"
    command = [sys.executable, str(preflight)]
    if semantic_probe_diagnostics:
        command.append("--semantic-diagnostic")
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            "canonical torch numerical preflight failed before measurement; refusing to spend "
            "the sweep on a host whose torch preflight fails its committed control contract")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, default=20, help="Farneback seeds, 0..n-1")
    p.add_argument("--raft-seeds", type=int, default=10, help="RAFT seeds, 0..n-1; 0 skips")
    p.add_argument("--out", default="results/flow_gain_seeds.json")
    p.add_argument("--only-raft", action="store_true",
                   help="keep the Farneback arms already in --out and redo the RAFT arm")
    p.add_argument("--semantic-probe-diagnostics", action="store_true",
                   help="independent semantic-replication mode: exact numerical probe output-hash "
                        "mismatches are recorded as provenance rather than aborting; runtime, "
                        "fixed-input, shape, byte-length and thread/capability controls still "
                        "fail closed. Never use this as byte-reproduction evidence.")
    args = p.parse_args(argv)
    try:
        out = require_output_admission(ROOT, Path(args.out))
    except ProtectedOutputError as exc:
        print(f"REFUSING: {exc}", file=sys.stderr)
        return 2

    probe_pre_measurement = _require_canonical_numeric_runtime(
        semantic_probe_diagnostics=args.semantic_probe_diagnostics)
    if args.raft_seeds > 0:
        _torch_preflight(semantic_probe_diagnostics=args.semantic_probe_diagnostics)

    seeds = list(range(args.seeds))
    farneback = FarnebackFlow()
    if args.only_raft:
        payload = json.loads(out.read_text())
    else:
        payload = {
            "what_this_is": (
                "The flow-gain sweep over texture seeds. The seed changes only the rendered "
                "texture; geometry, lens and depths are fixed, so the spread is the texture's "
                "and nothing else. Rendered synthetics under the corpus lens; no corpus access."),
            "published_seed": SEED,
            "numerical_runtime": {
                **canonical_provenance(os.environ),
                "numeric_probe_pre_measurement": probe_pre_measurement,
            },
            "pair_interval_s": PAIR_INTERVAL_S,
            "floor_ratio_expected": FLOOR_RATIO,
            "farneback_parameters": {"pyr_scale": farneback.pyr_scale, "levels": farneback.levels,
                                     "winsize": farneback.winsize, "iterations": farneback.iterations,
                                     "poly_n": farneback.poly_n, "poly_sigma": farneback.poly_sigma},
            "seeds": seeds,
            "farneback_by_width": {
                str(w): _arm(farneback, w, TRANSLATIONS_M, seeds) for w in WIDTHS},
            "farneback_fine_960": _arm(farneback, 960, FINE_M, seeds),
        }
    if args.raft_seeds > 0:
        raft, provenance = _load_raft_cpu(
            semantic_probe_diagnostics=args.semantic_probe_diagnostics)
        # The published seed is always included, so the CPU arm can be checked against the
        # published curve, which was measured on a CUDA device.
        raft_seeds = sorted(set(range(args.raft_seeds)) | {SEED})
        payload["raft"] = {
            "estimator": "raft-small",
            "weights": "Raft_Small_Weights.DEFAULT",
            **provenance,
            "device": "cpu",
            "seeds": raft_seeds,
            "by_width": {"960": _arm(raft, 960, TRANSLATIONS_M, raft_seeds)},
        }
        # Re-verify after the inference work but before writing: a numerical state change
        # introduced during the sweep is a refusal, not evidence. The probe is deterministic
        # under the canonical runtime, so stable execution writes the same actual readbacks either way.
        import torch as torch_post
        if args.semantic_probe_diagnostics:
            post_manifest, _ = diagnostic_torch_probes(torch_post, ROOT)
        else:
            post_manifest = verify_torch_probes(torch_post, ROOT)
        if post_manifest != provenance["numeric_probe_torch"]:
            raise RuntimeError(
                "canonical torch numerical probes changed between RAFT loading and artifact "
                "write; refusing to write measurement evidence")
    kept = _carry_over_raft(payload, out)
    if kept:
        print(f"kept the existing raft arm in {args.out} ({kept} seeds); it was not re-measured")
    if args.semantic_probe_diagnostics:
        probe_pre_write, _ = diagnostic_non_torch_probes(ROOT)
    else:
        probe_pre_write = verify_non_torch_probes(ROOT)
    if probe_pre_write != probe_pre_measurement:
        raise RuntimeError(
            "canonical numerical probes changed between measurement start and artifact write; "
            "refusing to write measurement evidence")
    numerical_runtime = payload.get("numerical_runtime")
    if not isinstance(numerical_runtime, dict):
        raise RuntimeError("measurement payload lacks numerical_runtime")
    numerical_runtime["numeric_probe_pre_artifact_write"] = probe_pre_write
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out, json.dumps(payload, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
