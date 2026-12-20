"""Appliqué and crown-cap outlines as anchor curves (ADR-0080): drawing, conversion from
the other outline kinds, files, scale models and mirror twins."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from envelopelab.curves.spec import CurveSpec
from envelopelab.export.scale_model import ScaleModel, scale_overlay
from envelopelab.project.model import (
    PROJECT_FORMAT_VERSION,
    dump_project,
    load_project_text,
)
from envelopelab.project.overlays import (
    as_curve,
    ellipse_curve,
    outline_points,
    overlay_layout,
    slice_corners,
)
from envelopelab.project.session import ProjectSession
from envelopelab.project.shape_groups import mirrored
from envelopelab.project.shapes import (
    DomeShape,
    ShapePlacement,
    cap_diameter,
    crown_curve,
    crown_of,
    default_shape,
    envelope_surface,
    to_primitive,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"
SESSION = ProjectSession.open(FIXTURE)


def _area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _overlay(**kw: Any) -> Any:
    from envelopelab.project.overlays import OverlaySpec

    return OverlaySpec(name="sun", placement=ShapePlacement(gore=2, tape_position=3.5), **kw)


def _square(r: float = 0.3) -> dict[str, Any]:
    pts = [(r, r), (-r, r), (-r, -r), (r, -r)]
    return {"anchors": [{"point": p} for p in pts], "closed": True}


# -- drawing ------------------------------------------------------------------------------


def test_a_curve_outline_is_drawn_from_its_anchors_and_turned() -> None:
    square = outline_points(_overlay(outline="curve", curve=_square()))
    assert _area(square) == pytest.approx(0.36)
    turned = outline_points(_overlay(outline="curve", curve=_square(), turn_deg=45.0))
    assert np.ptp(turned[:, 0]) == pytest.approx(0.6 * math.sqrt(2.0))
    # A four-arc circle of 1 m diameter drawn by 96 chords: area within 0.1 % of pi/4
    # (the chords cut 0.07 %, the cubic arcs bulge by 0.027 % of the radius at most).
    circle = outline_points(_overlay(outline="curve", curve=ellipse_curve(1.0, 1.0)))
    assert _area(circle) == pytest.approx(math.pi / 4.0, rel=1e-3)
    assert np.hypot(circle[:, 0], circle[:, 1]) == pytest.approx(0.5, rel=3e-4)


def test_a_symmetric_curve_is_one_slice_mirrored_round_the_centre() -> None:
    # A quarter arc from the first axis (up) to the second (across, two axes): a circle.
    quarter = {
        "anchors": [
            {"point": (0.0, 0.5), "handle_out": (-0.2761, 0.0)},
            {"point": (-0.5, 0.0), "handle_in": (0.0, 0.2761)},
        ],
        "closed": False,
    }
    p = outline_points(_overlay(outline="curve", symmetry=2, curve=quarter))
    assert _area(p) == pytest.approx(math.pi * 0.25, rel=1e-3)
    # The ends are taken onto their axes, so a slice a little off still closes.
    off = json.loads(json.dumps(quarter))
    off["anchors"][1]["point"] = (-0.5, 0.004)
    assert _area(outline_points(_overlay(outline="curve", symmetry=2, curve=off))) > 0.0


def test_a_curve_overlay_must_be_closed_or_one_open_slice() -> None:
    with pytest.raises(ValueError, match="needs its anchors"):
        _overlay(outline="curve")
    with pytest.raises(ValueError, match="open run"):
        _overlay(outline="curve", curve={**_square(), "closed": False})
    with pytest.raises(ValueError, match="open run"):
        _overlay(outline="curve", symmetry=3, curve=_square())
    bow = {"anchors": [{"point": p} for p in [(0, 0), (1, 1.3), (1, 0), (0, 1)]], "closed": True}
    with pytest.raises(ValueError, match="crosses itself"):
        outline_points(_overlay(outline="curve", curve=bow))


def test_a_curve_overlay_lays_out_on_the_envelope() -> None:
    surface = envelope_surface(SESSION.design, SESSION.patterns)
    band = surface.rows[1]
    s0 = 0.5 * (band.s_bottom + band.s_top)
    spec = _overlay(outline="curve", curve=ellipse_curve(0.5, 0.5))
    spec = spec.model_copy(update={"placement": ShapePlacement(gore=2, tape_position=s0)})
    layout = overlay_layout(spec, surface)
    assert layout.perimeter == pytest.approx(math.pi * 0.5, rel=1e-3)
    assert layout.warnings() == []


# -- conversion ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kw",
    [
        {"outline": "circle", "width": 0.8},
        {"outline": "ellipse", "width": 1.0, "height": 0.5, "turn_deg": 30.0},
        {"outline": "rectangle", "width": 1.0, "height": 0.4, "turn_deg": -20.0},
        {"outline": "polygon", "points": [(0, 0.5), (-0.4, -0.3), (0.4, -0.3)]},
        {"outline": "polygon", "points": [(0, 0.5), (-0.4, -0.3), (0.4, -0.3)], "smooth": True},
        {"outline": "outline", "points": [(0, 0), (40, 0), (40, 10), (0, 10)]},
        {"outline": "polygon", "symmetry": 5, "points": slice_corners([[0, 0.5]], 5).tolist()},
        {"outline": "polygon", "symmetry": 6, "points": [(-0.1, 0.5)]},
        {"outline": "polygon", "symmetry": 1, "points": [(0, 0.5), (-0.3, 0), (0, -0.5)]},
    ],
)
def test_every_outline_turns_into_a_curve_drawn_the_same(kw: dict[str, Any]) -> None:
    spec = _overlay(**kw)
    curve = as_curve(spec)
    assert curve.outline == "curve" and curve.curve is not None
    assert curve.turn_deg == spec.turn_deg and curve.symmetry == spec.symmetry
    before, after = outline_points(spec), outline_points(curve)
    # Area within 0.5 % (arcs and fitted curves within 1 mm), extent within 1 mm.
    assert _area(after) == pytest.approx(_area(before), rel=5e-3)
    assert after.max(axis=0) == pytest.approx(before.max(axis=0), abs=1e-3)
    assert after.min(axis=0) == pytest.approx(before.min(axis=0), abs=1e-3)
    assert as_curve(curve) is curve


# -- files, scale models, mirror twins ----------------------------------------------------


def test_curve_outlines_survive_save_and_load_and_are_left_out_when_unset() -> None:
    overlay = _overlay(outline="curve", curve=ellipse_curve(0.6, 0.4))
    plain = _overlay(width=0.5)
    dome = _dome(kind="curve", curve=_square(0.1))
    project = SESSION.project.model_copy(
        update={
            "state": SESSION.state.model_copy(
                update={"overlays": [overlay, plain.model_copy(update={"name": "moon"})]}
            )
        }
    )
    project = project.model_copy(
        update={"state": project.state.model_copy(update={"shapes": [dome]})}
    )
    text = dump_project(project)
    raw = json.loads(text)
    assert raw["format_version"] == PROJECT_FORMAT_VERSION == 16
    assert "curve" in raw["state"]["overlays"][0] and "curve" not in raw["state"]["overlays"][1]
    back = load_project_text(text)
    assert back.state.overlays[0] == overlay
    assert back.state.shapes[0].crown_shape == dome.crown_shape


def test_a_scale_model_scales_the_curve() -> None:
    spec = _overlay(outline="curve", curve=_square(0.3))
    small = scale_overlay(spec, ScaleModel(10.0))
    assert small.curve is not None
    assert _area(outline_points(small)) == pytest.approx(0.0036)


# -- crown caps ---------------------------------------------------------------------------


def _dome(**crown: Any) -> DomeShape:
    spec = default_shape("dome", SESSION.design, "X")
    assert isinstance(spec, DomeShape)
    return DomeShape.model_validate({**spec.model_dump(), "crown_shape": crown or None})


def test_a_crown_curve_shapes_the_cap_as_its_drawn_polygon() -> None:
    spec = _dome(kind="curve", curve=_square(0.05))
    crown = crown_of(spec)
    assert crown.kind == "polygon" and crown.size == pytest.approx(cap_diameter(spec))
    outline = crown.outline()
    assert _area(np.asarray(outline.points)) == pytest.approx(0.01)
    prim: Any = to_primitive(spec)
    assert prim.crown == crown
    with pytest.raises(ValueError, match="closed curve"):
        _dome(kind="curve", curve={**_square(0.05), "closed": False})
    with pytest.raises(ValueError, match="closed curve"):
        _dome(kind="curve")


@pytest.mark.parametrize(
    "crown",
    [
        None,
        {"kind": "ellipse", "width": 0.3, "length": 0.2, "turn_deg": 25.0},
        {"kind": "polygon", "points": [[0.1, 0.0], [0.0, 0.12], [-0.1, 0.0], [0.0, -0.1]]},
        {
            "kind": "polygon",
            "points": [[0.1, 0.0], [0.0, 0.12], [-0.1, 0.0], [0.0, -0.1]],
            "smooth": True,
        },
    ],
)
def test_every_cap_outline_turns_into_a_curve_drawn_the_same(crown: Any) -> None:
    spec = _dome(**(crown or {}))
    curve = crown_curve(spec)
    assert isinstance(curve, CurveSpec) and curve.closed
    before = (
        None if crown is None else np.asarray(crown_of(spec).outline().points, dtype=np.float64)
    )
    as_curve_spec = _dome(kind="curve", curve=curve.model_dump(mode="json"))
    after = np.asarray(crown_of(as_curve_spec).outline().points, dtype=np.float64)
    if before is None:  # the cap's circle
        r = 0.5 * cap_diameter(spec)
        assert _area(after) == pytest.approx(math.pi * r * r, rel=1e-3)
    else:
        assert _area(after) == pytest.approx(_area(before), rel=5e-3)


def test_a_mirror_twin_mirrors_the_crown_curve() -> None:
    curve = {
        "anchors": [
            {"point": (0.05, 0.0), "handle_out": (0.0, 0.02)},
            {"point": (0.0, 0.08)},
            {"point": (-0.03, -0.02)},
        ],
        "closed": True,
    }
    spec = _dome(kind="curve", curve=curve)
    data = mirrored(spec, 4.0, SESSION.design.gores.count)  # type: ignore[union-attr]
    anchors = data["crown_shape"]["curve"]["anchors"]
    assert [a["point"] for a in anchors] == [[-0.05, 0.0], [-0.0, 0.08], [0.03, -0.02]]
    assert anchors[0]["handle_out"] == [-0.0, 0.02]
