"""Basic shapes for revolved profiles (ADR-0078): whole profiles, tops and span pieces."""

from __future__ import annotations

import math

import numpy as np
import pytest

from envelopelab.curves.bezier import from_points
from envelopelab.curves.shapes import arc, join, line
from envelopelab.project.shape_profile import profile_from_shape, shape_span, shape_top
from envelopelab.project.shapes import RevolvedShape, ShapePlacement, to_primitive


def _path_points(anchors: list) -> np.ndarray:  # type: ignore[type-arg]
    from envelopelab.curves import BezierPath

    return BezierPath(tuple(anchors)).sample(128)


def test_an_arc_is_round_to_the_cubic_approximation() -> None:
    pts = _path_points(arc((1.0, 2.0), 0.5, -30.0, 200.0))
    r = np.hypot(pts[:, 0] - 1.0, pts[:, 1] - 2.0)
    assert np.abs(r / 0.5 - 1.0).max() < 3e-4  # 2.7e-4 at 90 deg per span, less below
    # The ends lie exactly at their angles; each span turns at most 90 deg.
    a = arc((0.0, 0.0), 1.0, 0.0, 180.0)
    assert len(a) == 3 and a[-1].point == pytest.approx((-1.0, 0.0))
    ell = _path_points(arc((0.0, 0.0), 2.0, 0.0, 90.0, radius_y=1.0))
    assert np.abs((ell[:, 0] / 2.0) ** 2 + ell[:, 1] ** 2 - 1.0).max() < 1e-3
    with pytest.raises(ValueError, match="turn"):
        arc((0.0, 0.0), 1.0, 10.0, 10.0)
    with pytest.raises(ValueError, match="start where"):
        join(line([(0, 0), (1, 0)]), line([(2, 0), (3, 0)]))


@pytest.mark.parametrize(
    ("kind", "width", "height", "opening"),
    [
        ("circle", 2.0, 0.0, 0.6),
        ("ellipse", 2.0, 3.0, 0.6),
        ("triangle", 1.0, 2.0, 0.0),
        ("rectangle", 1.0, 2.0, 0.0),
        ("teardrop", 2.0, 3.5, 0.6),
    ],
)
def test_every_profile_shape_has_its_sizes(
    kind: str, width: float, height: float, opening: float
) -> None:
    curve = profile_from_shape(kind, width, height, opening)  # type: ignore[arg-type]
    path = curve.path()
    pts = path.sample(128)
    base, tip = path.anchors[0].point, path.anchors[-1].point
    # On the base circle at the opening (or the base) radius, the tip on the axis.
    assert base[1] == 0.0 and tip[0] == pytest.approx(0.0, abs=1e-12)
    assert base[0] == pytest.approx(0.5 * (opening if opening else width))
    assert 2.0 * pts[:, 0].max() == pytest.approx(width, rel=3e-4)
    if kind == "circle":
        zc = math.sqrt(1.0 - 0.3**2)
        assert pts[:, 1].max() == pytest.approx(zc + 1.0, rel=1e-6)
    elif kind in ("ellipse", "triangle", "rectangle", "teardrop"):
        assert pts[:, 1].max() == pytest.approx(height, rel=1e-6)
    if kind == "rectangle":
        assert [a.point for a in path.anchors] == [(0.5, 0.0), (0.5, 2.0), (0.0, 2.0)]
    if kind == "teardrop":
        # The straight run to the point is tangent to the ball where it leaves it.
        t = path.anchors[-2]
        line_dir = np.subtract((0.0, 3.5), t.point)
        cross = line_dir[0] * t.handle_in[1] - line_dir[1] * t.handle_in[0]
        # Parallel within the 1 um rounding of the stored coordinates.
        assert abs(cross) < 1e-5 * np.linalg.norm(line_dir) * np.linalg.norm(t.handle_in)
    # It is a valid revolved profile.
    spec = RevolvedShape(
        name="R",
        placement=ShapePlacement(gore=2, tape_position=6.0),
        profile=[(0.5, 0.0), (0.0, 1.0)],
        curve=curve,
    )
    to_primitive(spec).validate()


def test_shapes_refuse_sizes_they_cannot_take() -> None:
    with pytest.raises(ValueError, match="opening"):
        profile_from_shape("circle", 1.0, 0.0, 1.2)
    with pytest.raises(ValueError, match="above the ball"):
        profile_from_shape("teardrop", 2.0, 1.5, 0.6)
    with pytest.raises(ValueError, match="height"):
        profile_from_shape("triangle", 1.0, 0.0)


def test_a_top_closes_a_stalk_on_the_axis() -> None:
    stalk = from_points([(0.3, 0.0), (0.2, 2.0)])
    ball = shape_top(stalk, 1, "ball", 1.0)
    pts = ball.sample(128)
    zc = 2.0 + math.sqrt(0.25 - 0.04)
    assert ball.anchors[1].point == (0.2, 2.0) and ball.anchors[-1].point[0] == pytest.approx(
        0.0, abs=1e-12
    )
    assert pts[:, 1].max() == pytest.approx(zc + 0.5, rel=1e-6)
    above = pts[pts[:, 1] > 2.0 + 1e-9]
    r = np.hypot(above[:, 0], above[:, 1] - zc)
    assert np.abs(r / 0.5 - 1.0).max() < 3e-4  # a true ball on the stalk
    cone = shape_top(stalk, 1, "cone", height=0.8)
    assert cone.anchors[-1].point == (0.0, 2.8) and cone.is_straight(1)
    flat = shape_top(stalk, 1, "flat")
    assert flat.anchors[-1].point == (0.0, 2.0)
    ell = shape_top(stalk, 1, "ellipse", 1.0, 1.5)
    assert ell.sample(64)[:, 1].max() == pytest.approx(3.5, rel=1e-6)
    with pytest.raises(ValueError, match="wider"):
        shape_top(stalk, 1, "ball", 0.3)


def test_a_span_becomes_an_arc_of_its_radius_bulging_either_way() -> None:
    path = from_points([(0.5, 0.0), (0.5, 1.0), (0.0, 1.2)])
    out = shape_span(path, 0, "arc", 1.0, outward=True)
    inward = shape_span(path, 0, "arc", 1.0, outward=False)
    for p, sign in ((out, 1.0), (inward, -1.0)):
        pts = p.sample(128)
        span = pts[(pts[:, 1] > 1e-6) & (pts[:, 1] < 1.0 - 1e-6) & (pts[:, 0] > 0.0)]
        # The circle of radius 1 through (0.5, 0) and (0.5, 1), its centre on the far side.
        centre = np.array([0.5 - sign * math.sqrt(1.0 - 0.25), 0.5])
        r = np.hypot(*(span - centre).T)
        assert np.abs(r - 1.0).max() < 3e-4
        assert sign * (span[:, 0].mean() - 0.5) > 0.0
    assert out.anchors[0].kind == "corner" and out.anchors[-1].point == (0.0, 1.2)
    assert shape_span(out, 0, "line").is_straight(0)
    with pytest.raises(ValueError, match="half the span"):
        shape_span(path, 0, "arc", 0.3)
