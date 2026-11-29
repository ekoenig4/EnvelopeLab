"""Feed holes placed from their shape's base point (ADR-0071): they move with the shape."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from envelopelab.features.primitives import PrimitiveError
from envelopelab.project import edits
from envelopelab.project.model import dump_project, load_project_text
from envelopelab.project.session import ProjectSession
from envelopelab.project.shapes import (
    DomeShape,
    FeedHole,
    ShapePlacement,
    default_shape,
    envelope_surface,
    hole_position,
    relative_hole,
    shape_design,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"


def _session() -> tuple[ProjectSession, DomeShape]:
    session = ProjectSession.open(FIXTURE)
    dome = default_shape("dome", session.design, "Pod")
    spec = DomeShape.model_validate(
        dome.model_copy(
            update={
                "placement": ShapePlacement(gore=4, tape_position=6.8),
                "base_radius": 0.8,
                "feed_holes": [FeedHole(across=0.25, up=-0.2, radius=0.06)],
            }
        ).model_dump()
    )
    edits.add_shape(session, spec)
    return session, spec


def test_a_hole_is_a_distance_round_and_up_from_the_base_point() -> None:
    session, spec = _session()
    surface = envelope_surface(session.design, session.patterns)
    s, theta = hole_position(spec.placement, spec.feed_holes[0], surface)
    assert s == pytest.approx(6.6)
    r = float(surface.radius_height(np.array([s]))[0][0])
    theta0 = surface.theta_at(4, 0.0)
    assert r * (theta - theta0) == pytest.approx(0.25)  # along the parallel at the hole
    back = relative_hole(spec.placement, surface, s, theta, 0.06)
    assert (back.across, back.up) == pytest.approx((0.25, -0.2), abs=1e-6)
    # Across the first seam the turn is taken the short way round.
    far = ShapePlacement(gore=1, tape_position=6.8, across=-0.45)
    hole = relative_hole(far, surface, 6.8, surface.theta_at(surface.gore_count, 0.45), 0.05)
    r0 = float(surface.radius_height(np.array([6.8]))[0][0])
    assert hole.across == pytest.approx(-0.1 * surface.gore_angle * r0, abs=1e-5)


def test_moving_the_shape_carries_its_holes() -> None:
    session, spec = _session()
    surface = envelope_surface(session.design, session.patterns)
    before = shape_design(spec, surface)
    assert edits.update_shape(session, "Pod", {"placement": {"gore": 6, "tape_position": 6.8}})
    moved = session.state.shapes[0]
    assert moved.feed_holes == spec.feed_holes
    after = shape_design(moved, surface)
    # Two gores round is a symmetry of the envelope: the hole sits in the same place
    # relative to the shape, two gores on.
    a, b = before.extra_feed_holes[0], after.extra_feed_holes[0]
    assert b.gore == a.gore + 2 and b.row == a.row
    np.testing.assert_allclose(b.chart_xy, a.chart_xy, atol=1e-9)


def test_a_hole_moved_off_the_envelope_is_refused() -> None:
    session, spec = _session()
    surface = envelope_surface(session.design, session.patterns)
    off = spec.model_copy(update={"feed_holes": [FeedHole(up=-10.0, radius=0.05)]})
    with pytest.raises(PrimitiveError, match="feed hole 1 .* off the envelope"):
        shape_design(off, surface)


def test_older_files_have_their_holes_converted_where_they_were() -> None:
    session, spec = _session()
    surface = envelope_surface(session.design, session.patterns)
    s, theta = hole_position(spec.placement, spec.feed_holes[0], surface)
    g = float(surface.gore_position(np.array([theta]))[0])
    data = json.loads(dump_project(session.project))
    assert data["format_version"] == 14
    data["format_version"] = 13
    data["state"]["shapes"][0]["feed_holes"] = [
        {"gore": int(math.floor(g)) + 1, "tape_position": s, "across": g % 1 - 0.5, "radius": 0.06}
    ]
    old = load_project_text(json.dumps(data))
    (hole,) = old.state.shapes[0].feed_holes
    assert (hole.across, hole.up, hole.radius) == pytest.approx((0.25, -0.2, 0.06), abs=1e-6)
