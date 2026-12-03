"""Tests for the scene and texture arguments of the gain sweep and for the single-plane and
texture control (`docs/DECISIONS.md` D090, M4)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from cyclegraph.signal.flow_farneback import FarnebackFlow
from cyclegraph.signal.gain import gain_curve, scaled_camera, sweep
from cyclegraph.signal.ports import Flow
from cyclegraph.signal.synthetic import (
    BACKGROUND_DISTANCE_M,
    HAND_DISTANCE_M,
    TEXTURE_DIVISORS,
    Scene,
    hand_box_for,
    pink_texture,
    render_pair,
    texture,
)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_flow_gain_controls as controls  # noqa: E402

WIDTH = 480
PAIR = 1.0 / 30.0


def _doc() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((ROOT / "results" / "flow_gain_controls.json").read_text())
    return doc


def _arm(doc: dict[str, Any], name: str, plane: str) -> dict[str, Any]:
    arm: dict[str, Any] = next(a for a in doc["arms"]
                               if a["texture"] == name and a["plane"] == plane)
    return arm


def test_the_default_texture_is_unchanged_by_the_new_argument() -> None:
    assert TEXTURE_DIVISORS == (16, 8, 4)
    assert np.array_equal(texture(90, 160, seed=3), texture(90, 160, seed=3, divisors=(16, 8, 4)))
    assert not np.array_equal(texture(90, 160, seed=3), texture(90, 160, seed=3, divisors=(8, 4, 2)))


def test_passing_the_published_texture_explicitly_renders_the_published_pair() -> None:
    cam = scaled_camera(WIDTH)
    scene = Scene(camera=cam, hand_box=hand_box_for(cam))
    a = render_pair(scene, translation_m=(0.02, 0.0, 0.0), seed=11)
    b = render_pair(scene, translation_m=(0.02, 0.0, 0.0), seed=0,
                    texture_image=texture(cam.height, cam.width, seed=11))
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_a_texture_of_the_wrong_shape_is_refused_not_resized() -> None:
    cam = scaled_camera(WIDTH)
    scene = Scene(camera=cam, hand_box=hand_box_for(cam))
    with pytest.raises(ValueError, match="not resized"):
        render_pair(scene, translation_m=(0.02, 0.0, 0.0),
                    texture_image=np.zeros((10, 10), dtype=np.uint8))


def test_pink_noise_is_deterministic_full_range_and_low_frequency_heavy() -> None:
    a = pink_texture(128, 256, seed=1)
    assert a.dtype == np.uint8 and a.shape == (128, 256)
    assert np.array_equal(a, pink_texture(128, 256, seed=1))
    assert not np.array_equal(a, pink_texture(128, 256, seed=2))
    assert a.min() == 0 and a.max() == 255
    spectrum = np.abs(np.fft.rfft2(a.astype(np.float64) - a.mean()))
    assert spectrum[1:4, 1:4].mean() > 10 * spectrum[40:60, 80:120].mean()


def test_the_default_sweep_is_the_published_one() -> None:
    """The new arguments must not move a published number: seed 11 at 960x540, first two
    grid points, against `results/flow_displacement_gain.json`."""
    published = json.loads((ROOT / "results" / "flow_displacement_gain.json").read_text())
    theirs = next(s for s in published["scales"] if s["frame_size"] == [960, 540])
    scale = sweep(960, FarnebackFlow(), theirs["pair_interval_s"], translations_m=(0.005, 0.01))
    for mine, row in zip(scale["rows"], theirs["rows"]):
        assert mine["hand_displacement_px"] == row["hand_displacement_px"]
        assert mine["true_speed_mm_s"] == row["true_speed_mm_s"]
        # Farneback is OpenCV code and its last digits depend on the build; these two points
        # are below the knee, where the builds agree closely (`docs/REPRODUCTION.md`).
        assert mine["gain"] == pytest.approx(row["gain"], abs=0.02)
    assert set(scale) == set(theirs)  # no key added to a published record


class _Exact:
    """An estimator that returns the true field of a one-plane scene: a uniform shift."""

    def __init__(self, shift_px: float) -> None:
        self.shift_px = shift_px

    def flow(self, first: npt.NDArray[np.uint8], second: npt.NDArray[np.uint8]) -> Flow | None:
        field = np.zeros((*first.shape, 2), dtype=np.float32)
        field[..., 0] = self.shift_px
        return field


def test_a_single_plane_scene_has_one_motion_everywhere() -> None:
    """With the background at the hand's distance the true field is uniform, so an estimator
    returning that one shift has gain 1 in the hand box. With two planes the same estimator
    cannot be right in both, which is what makes the single plane a control."""
    one = sweep(WIDTH, _Exact(1.0), PAIR, translations_m=(0.02,),
                background_distance_m=HAND_DISTANCE_M)
    true_px = one["rows"][0]["hand_displacement_px"]
    exact = sweep(WIDTH, _Exact(-true_px), PAIR, translations_m=(0.02,),
                  background_distance_m=HAND_DISTANCE_M)
    assert exact["rows"][0]["gain"] == pytest.approx(1.0, abs=0.02)
    two = sweep(WIDTH, _Exact(-true_px), PAIR, translations_m=(0.02,))
    assert two["rows"][0]["hand_displacement_px"] == pytest.approx(true_px, rel=0.02)


def test_the_sweep_refuses_a_background_nearer_than_the_hand() -> None:
    with pytest.raises(ValueError):
        sweep(WIDTH, _Exact(1.0), PAIR, background_distance_m=0.2)
    with pytest.raises(ValueError):
        sweep(WIDTH, _Exact(1.0), PAIR, hand_distance_m=0.0)


def test_gain_curve_takes_the_scene_and_a_texture_without_patching() -> None:
    cam = scaled_camera(WIDTH)
    image = pink_texture(cam.height, cam.width, seed=5)
    curve = gain_curve(FarnebackFlow(), width=WIDTH, translations_m=(0.005, 0.01),
                       background_distance_m=HAND_DISTANCE_M, texture_image=image)
    assert curve.knee_px is not None and curve.collapse_px is None
    assert BACKGROUND_DISTANCE_M > HAND_DISTANCE_M


def test_a_control_arm_regenerates() -> None:
    """One seed of one arm, recomputed, equals the committed row."""
    committed = _arm(_doc(), "pink_1_over_f", "single_plane")
    import cv2

    doc = _doc()
    fresh = controls.arm("pink_1_over_f", "single_plane", [0], translations_m=(0.005, 0.04))
    mine = fresh["per_seed"][0]["gains"]
    theirs = [committed["per_seed"][0]["gains"][i] for i in (0, 4)]
    assert mine[0] == pytest.approx(theirs[0], abs=0.02)  # below the knee, any build
    if cv2.__version__ == doc["opencv_version"] and np.__version__ == doc["numpy_version"]:
        assert mine == pytest.approx(theirs, abs=2e-4)  # the build that wrote the file


def test_the_published_two_plane_arm_equals_the_published_seed_sweep() -> None:
    """The control's reference arm is the published sweep, seed for seed, or the comparison
    with the single plane is between two different instruments."""
    seeds = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    published = seeds["farneback_by_width"]["960"]["per_seed"]
    mine = _arm(_doc(), "octaves_16_8_4", "two_plane")["per_seed"]
    assert [s["seed"] for s in mine] == [s["seed"] for s in published]
    differing = 0
    for a, b in zip(mine, published):
        # One unit in the fourth decimal: the published file was written on another build and
        # one value of 180 regenerates a rounding step away (`docs/DECISIONS.md` D086, D091).
        assert a["gains"] == pytest.approx(b["gains"], abs=1.5e-4)
        differing += sum(1 for x, y in zip(a["gains"], b["gains"]) if x != y)
    assert differing <= 2


def test_the_control_artefact_is_complete_and_labelled() -> None:
    doc = _doc()
    assert doc["post_hoc"] is True and "D090" in doc["decision"]
    assert "reviewer" in doc["what_this_is_not"]
    assert doc["seeds"] == list(range(20))
    assert {(a["texture"], a["plane"]) for a in doc["arms"]} == {
        (t, p) for t in controls.TEXTURES for p in controls.PLANES}
    for arm in doc["arms"]:
        assert arm["n_seeds"] == 20 and len(arm["by_displacement"]) == 9
        expected = 0.45 if arm["plane"] == "single_plane" else 2.5
        assert arm["background_distance_m"] == expected


def test_the_single_plane_reading_matches_the_retraction() -> None:
    """D090: if single-plane gain is below 0.5 at 45.5 px on the published texture, the
    depth-discontinuity sentence is retracted. The retraction exists exactly when it does."""
    arm = _arm(_doc(), "octaves_16_8_4", "single_plane")
    column = min(arm["by_displacement"], key=lambda c: abs(c["hand_displacement_px"] - 45.5))
    triggered = column["mean"] < 0.5
    retractions = (ROOT / "docs" / "RETRACTIONS.md").read_text()
    assert ("results/flow_gain_controls.json" in retractions) == triggered
