"""Concave parts of a revolved shape's profile (ADR-0075): found, located and snapped to."""

from __future__ import annotations

import math

import numpy as np
import pytest

from envelopelab.project.shape_profile import (
    CONCAVE_SNAP,
    concave_parts,
    meridian_curvature,
    snap_split_fraction,
    split_points,
)
from envelopelab.project.shapes import RevolvedShape, ShapePlacement

#: A stalk narrowing to a neck, then a ball (the neck is concave).
STALK_AND_BALL = [
    (0.44, 0.0),
    (0.30, 1.2),
    (0.30, 1.55),
    (0.55, 1.85),
    (0.6, 2.15),
    (0.45, 2.5),
    (0.0, 2.7),
]


def _spec(profile: list[tuple[float, float]], splits: list[float] | None = None) -> RevolvedShape:
    return RevolvedShape(
        name="Antenna",
        placement=ShapePlacement(gore=3, tape_position=10.0),
        profile=profile,
        gores=12,
        splits=splits or [],
    )


def test_the_neck_of_a_stalk_and_ball_is_its_one_concave_part() -> None:
    spec = _spec(STALK_AND_BALL)
    (part,) = concave_parts(spec)
    # The sharpest bend lies in the neck, between the stalk's top and the ball.
    assert 1.4 < part.sharpest.zeta < 1.9 and 0.28 < part.sharpest.rho < 0.5
    assert part.start.fraction < part.sharpest.fraction < part.end.fraction
    assert part.bend > 20.0 and part.radius > 0.0
    # The reported points lie on the skin meridian at their fractions.
    on = split_points(_spec(STALK_AND_BALL, [part.sharpest.fraction]))[0]
    assert on == pytest.approx((part.sharpest.rho, part.sharpest.zeta), abs=2e-3)
    assert part.outline[0] == pytest.approx((part.start.rho, part.start.zeta))
    # The ball and the stalk are convex or straight.
    s, _xy, kappa = meridian_curvature(spec)
    ball = s / s[-1] > part.end.fraction + 0.05
    assert np.all(kappa[ball] > -1.0 / s[-1])


def test_convex_and_straight_profiles_have_none() -> None:
    cone = [(0.5, 0.0), (0.2, 1.5)]
    t = np.linspace(0.0, 0.5 * math.pi, 9)
    dome = [(float(0.8 * math.cos(a)), float(0.6 * math.sin(a))) for a in t]
    dome[-1] = (0.0, 0.6)
    assert concave_parts(_spec(cone)) == [] and concave_parts(_spec(dome)) == []


def test_a_split_near_a_concave_point_snaps_onto_it() -> None:
    spec = _spec(STALK_AND_BALL)
    (part,) = concave_parts(spec)
    f = part.sharpest.fraction
    assert snap_split_fraction(spec, f + 0.5 * CONCAVE_SNAP) == f
    assert snap_split_fraction(spec, f - 0.9 * CONCAVE_SNAP) in {
        f,
        part.start.fraction,
    }
    far = part.end.fraction + 3 * CONCAVE_SNAP
    assert snap_split_fraction(spec, far) == far
