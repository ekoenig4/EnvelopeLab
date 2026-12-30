"""Fast drawing previews of special shapes (ADR-0051) and their moves (ADR-0089)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from envelopelab.features.primitives import PrimitiveError, preview_primitive
from envelopelab.features.scene import designed_display
from envelopelab.project.session import ProjectSession
from envelopelab.project.shapes import (
    MeshShape,
    ShapePlacement,
    default_shape,
    display_motion,
    display_offset,
    drag_motion,
    envelope_surface,
    mesh_shape,
    moved_points,
    shape_design,
    shape_preview,
    to_primitive,
)
from envelopelab.validation.primitives import ellipsoid_mesh

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"
SESSION = ProjectSession.open(FIXTURE)
SURFACE = envelope_surface(SESSION.design, SESSION.patterns)


@pytest.mark.parametrize("kind", ["dome", "tube", "revolved"])
def test_the_preview_skin_is_the_designed_skin(kind: str) -> None:
    spec = default_shape(kind, SESSION.design, "X")  # type: ignore[arg-type]
    preview = shape_preview(spec, SURFACE)
    full = shape_design(spec, SURFACE)
    assert preview.preview and not full.preview
    # Drawing only: nothing that a result is made of.
    assert preview.pieces == [] and preview.checks == [] and preview.marks == []
    np.testing.assert_allclose(preview.base_point, full.base_point, atol=1e-12)
    np.testing.assert_allclose(preview.axis, full.axis, atol=1e-12)
    a = designed_display(preview, rows=14, per_piece=3)
    b = designed_display(full, rows=14, per_piece=3)
    np.testing.assert_array_equal(a.triangles, b.triangles)
    np.testing.assert_array_equal(a.piece, b.piece)
    # Fewer footprint samples move the skin by well under the geometry tolerance (1 mm).
    assert float(np.abs(a.points - b.points).max()) < 1e-4


def test_a_shape_that_does_not_fit_has_no_preview() -> None:
    spec = default_shape("dome", SESSION.design, "X")
    bad = spec.model_copy(
        update={"placement": spec.placement.model_copy(update={"tape_position": -1.0})}
    )
    with pytest.raises(PrimitiveError):
        preview_primitive(to_primitive(bad), SURFACE)


def _pod(gore: int = 3, tape: float = 6.0, across: float = 0.1) -> MeshShape:
    mesh = ellipsoid_mesh(0.8, 0.8, 0.7, -0.1)
    place = ShapePlacement(gore=gore, tape_position=tape, across=across)
    spec = mesh_shape("Pod", np.asarray(mesh.vertices), np.asarray(mesh.triangles), place)
    return MeshShape.model_validate({**spec.model_dump(), "cap_diameter": 0.3, "splits": [0.5]})


def test_the_preview_of_a_mesh_shape_is_its_designed_skin() -> None:
    spec = _pod()
    preview, full = shape_preview(spec, SURFACE), shape_design(spec, SURFACE)
    assert preview.preview and preview.pieces == [] and preview.checks == []
    np.testing.assert_array_equal(preview.footprint_points, full.footprint_points)
    a, b = designed_display(preview), designed_display(full)
    np.testing.assert_array_equal(a.points, b.points)
    np.testing.assert_array_equal(a.triangles, b.triangles)
    np.testing.assert_array_equal(a.piece, b.piece)
    assert len(a.seams) == len(b.seams)


@pytest.mark.parametrize("kind", ["dome", "revolved", "mesh"])
def test_a_shape_moved_round_the_envelope_is_drawn_exactly_where_it_is_placed(kind: str) -> None:
    # On a surface of revolution a move round the axis is a rigid turn: no error at all.
    design = SESSION.design
    spec: Any = _pod() if kind == "mesh" else default_shape(kind, design, "X")  # type: ignore[arg-type]
    old = shape_design(spec, SURFACE)
    assert display_motion(design, old, spec.placement) is None
    there = spec.placement.model_copy(update={"gore": spec.placement.gore + 2})
    new = shape_design(spec.model_copy(update={"placement": there}), SURFACE)
    motion = display_motion(design, old, there)
    assert motion is not None
    moved = moved_points(motion, designed_display(old).points + display_offset(design, old))
    placed = designed_display(new).points + display_offset(design, new)
    np.testing.assert_allclose(moved, placed, atol=1e-9)


def test_a_moved_and_leaned_shape_keeps_its_form_and_sits_at_the_new_base_point() -> None:
    design = SESSION.design
    spec = default_shape("dome", design, "X")
    old = shape_design(spec, SURFACE)
    there = spec.placement.model_copy(
        update={"tape_position": spec.placement.tape_position + 1.0, "lean_deg": 15.0}
    )
    new = shape_design(spec.model_copy(update={"placement": there}), SURFACE)
    motion = display_motion(design, old, there)
    assert motion is not None
    turn = motion[:3, :3]
    np.testing.assert_allclose(turn @ turn.T, np.eye(3), atol=1e-12)
    assert np.linalg.det(turn) == pytest.approx(1.0)
    base = moved_points(motion, old.base_point + display_offset(design, old))
    np.testing.assert_allclose(base, new.base_point + display_offset(design, new), atol=1e-9)
    np.testing.assert_allclose(turn @ old.axis, new.axis, atol=1e-12)
    # Dragged on from there: the two motions together end where one from the start would.
    last = there.model_copy(update={"gore": there.gore + 1})
    onward = drag_motion(design, old, there, last)
    whole = display_motion(design, old, last)
    assert whole is not None
    np.testing.assert_allclose(onward @ motion, whole, atol=1e-9)
    np.testing.assert_allclose(
        drag_motion(design, old, there, spec.placement) @ motion, np.eye(4), atol=1e-9
    )


def test_a_placement_off_the_envelope_moves_nothing() -> None:
    old = shape_design(default_shape("dome", SESSION.design, "X"), SURFACE)
    off = old.primitive.placement
    for change in ({"gore": 999}, {"tape_position": 1e6}):
        there = ShapePlacement(gore=off.gore, tape_position=off.tape_position)
        assert display_motion(SESSION.design, old, there.model_copy(update=change)) is None
