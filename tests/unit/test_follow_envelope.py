"""Shapes, overlays and symmetry axes keep their place on the balloon when its gore count,
size or profile changes (ADR-0072)."""

from __future__ import annotations

from pathlib import Path

import pytest

from envelopelab.project import edits
from envelopelab.project.overlays import OverlaySpec
from envelopelab.project.session import ProjectSession
from envelopelab.project.shape_groups import follow_envelope
from envelopelab.project.shapes import DomeShape, FeedHole, ShapePlacement, default_shape

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"


def _session() -> ProjectSession:
    session = ProjectSession.open(FIXTURE)  # 8 gores
    dome = default_shape("dome", session.design, "Pod")
    spec = dome.model_copy(
        update={
            "placement": ShapePlacement(gore=3, tape_position=6.8, across=0.25, lean_deg=10.0),
            "feed_holes": [FeedHole(across=0.1, up=-0.2, radius=0.05)],
        }
    )
    edits.add_shape(session, DomeShape.model_validate(spec.model_dump()))
    edits.add_overlay(
        session,
        OverlaySpec(name="sun", placement=ShapePlacement(gore=6, tape_position=3.5)),
    )
    edits.add_symmetry_axis(session, "Face", 4.0)
    return session


def _g(pl: ShapePlacement) -> float:
    return pl.gore - 0.5 + pl.across


def test_more_gores_keep_every_placement_at_the_same_angle() -> None:
    session = _session()
    edits.mirror_shape(session, "Pod", "Face")
    assert edits.set_gore_count(session, 12)
    shapes = {s.name: s for s in session.state.shapes}
    pod = shapes["Pod"]
    assert _g(pod.placement) == pytest.approx(2.75 * 12 / 8)  # gore 5, -0.375 across
    assert (pod.placement.gore, pod.placement.tape_position) == (5, 6.8)
    assert pod.placement.lean_deg == 10.0 and pod.feed_holes == [
        FeedHole(across=0.1, up=-0.2, radius=0.05)
    ]
    assert _g(session.state.overlays[0].placement) == pytest.approx(5.5 * 12 / 8)
    assert session.state.symmetry_axes[0].line == pytest.approx(6.0)
    # The twin is still the mirror image across the moved axis.
    twin = shapes["Pod mirror"]
    assert (_g(pod.placement) + _g(twin.placement)) % 12 == pytest.approx(12.0 % 12)
    session.undo()
    assert session.state.shapes[0].placement.gore == 3


def test_a_larger_envelope_keeps_every_placement_at_its_share_of_the_tape() -> None:
    session = _session()
    before = edits._gore_frame(session)[1]
    assert edits.set_lock_target(session, "height", 20.0)
    after = edits._gore_frame(session)[1]
    assert after > before
    pod = session.state.shapes[0]
    assert pod.placement.tape_position == pytest.approx(6.8 * after / before, abs=1e-6)
    assert session.state.overlays[0].placement.tape_position == pytest.approx(
        3.5 * after / before, abs=1e-6
    )
    assert pod.placement.gore == 3 and pod.placement.across == 0.25


def test_an_edit_that_keeps_the_frame_moves_nothing() -> None:
    session = _session()
    shapes = session.state.shapes
    assert edits.add_zone(session, "spare", session.design.zones[next(iter(session.design.zones))])
    assert session.state.shapes == shapes
    data = [{"placement": {"gore": 2, "tape_position": 3.0, "across": 0.1}}]
    assert not follow_envelope(data, [], (8, 10.0), (8, 10.0))
    assert data[0]["placement"] == {"gore": 2, "tape_position": 3.0, "across": 0.1}
