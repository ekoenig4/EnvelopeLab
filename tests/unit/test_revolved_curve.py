"""Revolved special shapes with an anchor-and-handle profile (ADR-0077)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from envelopelab.curves import CurveSpec
from envelopelab.curves.bezier import from_points, move_anchors
from envelopelab.export.scale_model import scale_primitive
from envelopelab.features.primitives import Revolved, _developable
from envelopelab.project import edits
from envelopelab.project.model import dump_project, load_project_text
from envelopelab.project.session import ProjectSession
from envelopelab.project.shape_profile import (
    MIN_RADIUS,
    concave_parts,
    constrain_curve,
    curve_to_points,
    profile_to_curve,
)
from envelopelab.project.shapes import RevolvedShape, ShapePlacement, to_primitive

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"
STALK_AND_BALL = [
    (0.44, 0.0),
    (0.30, 1.2),
    (0.30, 1.55),
    (0.55, 1.85),
    (0.6, 2.15),
    (0.45, 2.5),
    (0.0, 2.7),
]


def _spec(**kw: object) -> RevolvedShape:
    data: dict[str, object] = {
        "name": "Antenna",
        "placement": ShapePlacement(gore=3, tape_position=6.8),
        "profile": STALK_AND_BALL,
        "gores": 12,
    }
    data.update(kw)
    return RevolvedShape.model_validate(data)


def _meridian(spec: RevolvedShape) -> np.ndarray:
    prim = to_primitive(spec)
    assert isinstance(prim, Revolved)
    rho, zeta = prim._full_meridian(2001)
    return np.column_stack([rho, zeta])


def test_a_converted_profile_follows_the_points_within_the_tolerance() -> None:
    spec = _spec()
    curve = profile_to_curve(spec, 1e-3)
    assert len(curve.anchors) < len(STALK_AND_BALL) + 4
    conv = _spec(curve=curve.model_dump())
    # The anchors are the profile; the base on the base circle, the tip on the axis.
    assert conv.profile[0][1] == 0.0 and conv.profile[-1] == pytest.approx((0.0, 2.7))
    assert [tuple(a.point) for a in conv.curve.anchors] == conv.profile  # type: ignore[union-attr]
    a, b = _meridian(spec), _meridian(conv)
    from envelopelab.curves.fit import deviation

    assert deviation(conv.curve.path(), a) < 1.1e-3  # type: ignore[union-attr]
    assert np.abs(b[:, 0]).min() >= 0.0
    # Splits and concave parts are measured on the curve's meridian.
    (part,) = concave_parts(conv)
    assert 1.4 < part.sharpest.zeta < 1.9
    # Back to points: a spline through them follows the curve.
    back = _spec(profile=curve_to_points(conv))
    assert np.max(np.hypot(*(_meridian(back) - b).T)) < 5e-3


def test_curve_rules_and_validation() -> None:
    path = from_points([(0.4, 0.1), (0.0005, 1.0), (0.2, 2.0)])
    held = constrain_curve(path, on_axis=True)
    assert held.anchors[0].point == (0.4, 0.0)
    assert held.anchors[1].point == (MIN_RADIUS, 1.0)
    assert held.anchors[-1].point == (0.0, 2.0)
    with pytest.raises(ValueError, match="base circle"):
        _spec(curve=CurveSpec.of(path).model_dump())
    with pytest.raises(ValueError, match="open curve"):
        _spec(curve={**CurveSpec.of(held).model_dump(), "closed": True})
    assert "curve" not in _spec().model_dump(mode="json")


def test_a_curve_scales_with_a_scale_model_and_is_no_frustum_when_bent() -> None:
    conv = _spec(curve=profile_to_curve(_spec()).model_dump())
    prim = to_primitive(conv)
    assert isinstance(prim, Revolved)
    small = scale_primitive(prim, 0.1)
    assert isinstance(small, Revolved) and small.curve is not None
    np.testing.assert_allclose(
        small._full_meridian(201), np.asarray(prim._full_meridian(201)) * 0.1, atol=1e-9
    )
    cone = _spec(profile=[(0.5, 0.0), (0.2, 1.5)])
    assert _developable(to_primitive(cone))
    bent = _spec(
        profile=[(0.5, 0.0), (0.2, 1.5)],
        curve={
            "anchors": [
                {"point": (0.5, 0.0), "handle_out": (0.1, 0.5)},
                {"point": (0.2, 1.5)},
            ]
        },
    )
    assert not _developable(to_primitive(bent))


def test_curves_are_saved_in_format_15_and_edits_move_the_profile() -> None:
    session = ProjectSession.open(FIXTURE)
    edits.add_shape(session, _spec())
    data = json.loads(dump_project(session.project))
    assert data["format_version"] == 15 and "curve" not in data["state"]["shapes"][0]
    curve = profile_to_curve(_spec())
    assert edits.update_shape(session, "Antenna", {"curve": curve.model_dump(mode="json")})
    path = session.state.shapes[0].curve.path()  # type: ignore[union-attr]
    moved = move_anchors(path, [2], 0.05, 0.0)
    assert edits.update_shape(
        session, "Antenna", {"curve": CurveSpec.of(moved).model_dump(mode="json")}
    )
    spec = session.state.shapes[0]
    assert isinstance(spec, RevolvedShape) and spec.profile[2][0] == pytest.approx(
        moved.anchors[2].point[0]
    )
    back = load_project_text(dump_project(session.project))
    assert back.state.shapes[0].curve == spec.curve  # type: ignore[union-attr]
    data = json.loads(dump_project(session.project))
    del data["state"]["shapes"][0]["curve"]
    data["format_version"] = 14
    old = load_project_text(json.dumps(data))
    assert old.format_version == 15 and old.state.shapes[0].curve is None  # type: ignore[union-attr]
