"""Bézier paths with anchors and tangent handles (ADR-0076): evaluation, edits, fitting."""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from envelopelab.curves import Anchor, BezierPath, CurveSpec, fit_polyline
from envelopelab.curves.bezier import (
    curve_span,
    delete_anchor,
    from_points,
    insert_at,
    move_anchors,
    move_handle,
    rotation_matrix,
    scale_matrix,
    set_kind,
    split_span,
    straighten_span,
    transform,
)
from envelopelab.curves.fit import corners, deviation

#: A quarter circle of radius R by one cubic: handles k R long, k = 4/3 (sqrt 2 - 1)
#: (the classic approximation, radial error 0.027 % [Riskus 2006]).
K = 4.0 / 3.0 * (math.sqrt(2.0) - 1.0)
R = 2.0


def _quarter() -> BezierPath:
    return BezierPath(
        (
            Anchor((R, 0.0), handle_out=(0.0, K * R), kind="corner"),
            Anchor((0.0, R), handle_in=(K * R, 0.0), kind="corner"),
        )
    )


def _hausdorff(a: BezierPath, b: BezierPath) -> float:
    """Largest distance between the two curves (each one's samples to the other)."""
    return max(deviation(b, a.sample(256)), deviation(a, b.sample(256)))


def test_the_curve_passes_through_its_anchors_and_a_quarter_circle_is_round() -> None:
    q = _quarter()
    pts = q.sample(256)
    assert pts[0] == pytest.approx((R, 0.0)) and pts[-1] == pytest.approx((0.0, R))
    radius = np.hypot(pts[:, 0], pts[:, 1])
    assert np.abs(radius / R - 1.0).max() < 3e-4  # the 0.027 % of the approximation
    assert q.length() == pytest.approx(0.5 * math.pi * R, rel=3e-4)
    kappa = q.curvature(256)
    assert np.abs(kappa * R - 1.0).max() < 0.06  # curvature of the cubic quarter circle
    # A span with no handles is straight, its curvature zero.
    line = from_points([(0.0, 0.0), (1.0, 1.0)])
    assert line.is_straight(0) and np.allclose(line.curvature(), 0.0)
    assert np.allclose(
        np.diff(line.sample(10), axis=0)[:, 0], np.diff(line.sample(10), axis=0)[:, 1]
    )


def test_inserting_an_anchor_keeps_the_curve_and_deleting_it_restores_it() -> None:
    q = _quarter()
    split = split_span(q, 0, 0.37)
    assert len(split.anchors) == 3 and split.anchors[1].kind == "smooth"
    assert _hausdorff(q, split) < 3e-5  # the polyline chord error
    # The new anchor's handles are opposite (a continuous tangent).
    a = split.anchors[1]
    cross = a.handle_in[0] * a.handle_out[1] - a.handle_in[1] * a.handle_out[0]
    assert abs(cross) < 1e-12 and np.dot(a.handle_in, a.handle_out) < 0
    back = delete_anchor(split, 1)
    assert len(back.anchors) == 2 and _hausdorff(q, back) < 3e-5
    path, k = insert_at(q, (1.5, 1.5))
    assert k == 1 and _hausdorff(q, path) < 3e-5


def test_handles_follow_the_anchor_kind() -> None:
    base = split_span(_quarter(), 0, 0.5)
    for kind in ("smooth", "symmetric", "corner"):
        p = set_kind(base, 1, kind)
        before = np.asarray(p.anchors[1].handle_in)
        moved = move_handle(p, 1, "out", (0.3, 0.1))
        a = moved.anchors[1]
        hin, hout = np.asarray(a.handle_in), np.asarray(a.handle_out)
        assert hout == pytest.approx((0.3, 0.1))
        if kind == "corner":
            assert hin == pytest.approx(before)
        else:
            assert abs(hin[0] * hout[1] - hin[1] * hout[0]) < 1e-12 and hin @ hout < 0
            if kind == "symmetric":
                assert np.linalg.norm(hin) == pytest.approx(np.linalg.norm(hout))
            else:
                assert np.linalg.norm(hin) == pytest.approx(np.linalg.norm(before))
    # Moving an anchor carries its handles: the control points move together.
    p = move_anchors(base, [1], 0.1, -0.2)
    assert p.span(0)[2] - base.span(0)[2] == pytest.approx((0.1, -0.2))


def test_soft_selection_moves_neighbours_partly() -> None:
    line = from_points([(0.0, float(z)) for z in range(6)])
    moved = move_anchors(line, [2], 1.0, 0.0, radius=2.5, falloff="linear")
    dx = moved.points[:, 0]
    assert dx[2] == pytest.approx(1.0) and dx[5] == 0.0
    assert dx[0] == pytest.approx(1 - 2 / 2.5)  # 2 m away: weight 1 - 2/2.5
    assert dx[1] == pytest.approx(1 - 1 / 2.5) and dx[3] == pytest.approx(1 - 1 / 2.5)


def test_scale_rotate_and_span_shape() -> None:
    q = _quarter()
    big = transform(q, scale_matrix(2.0, 2.0))
    assert big.length() == pytest.approx(2.0 * q.length(), rel=1e-9)
    turned = transform(q, rotation_matrix(90.0))
    assert turned.anchors[0].point == pytest.approx((0.0, R))
    assert turned.anchors[0].handle_out == pytest.approx((-K * R, 0.0))
    straight = straighten_span(q, 0)
    assert straight.is_straight(0)
    curved = curve_span(straight, 0)
    assert not curved.is_straight(0) and curved.anchors[0].point == q.anchors[0].point


def test_a_dense_circle_is_fitted_with_few_anchors_within_the_tolerance() -> None:
    t = np.linspace(0.0, math.pi, 400)
    arc = np.column_stack([np.cos(t), np.sin(t)])
    path = fit_polyline(arc, tolerance=1e-4)
    assert len(path.anchors) <= 5  # a cubic spans 45 deg of a circle within 0.1 mm
    assert deviation(path, arc) <= 1.05e-4
    assert path.anchors[0].point == pytest.approx(arc[0]) and path.anchors[
        -1
    ].point == pytest.approx(arc[-1])
    assert all(a.kind == "smooth" for a in path.anchors[1:-1])
    # A closed circle: no corners, smooth all round.
    full = np.column_stack([np.cos(2 * t[:-1]), np.sin(2 * t[:-1])])
    ring = fit_polyline(full, tolerance=1e-4, closed=True)
    assert ring.closed and deviation(ring, full) <= 1.05e-4
    assert all(a.kind == "smooth" for a in ring.anchors)


def test_corners_and_kept_points_are_anchors_exactly() -> None:
    square = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
    dense = np.vstack(
        [np.linspace(square[i], square[(i + 1) % 4], 20, endpoint=False) for i in range(4)]
    )
    assert corners(dense, closed=True) == [0, 20, 40, 60]
    path = fit_polyline(dense, 1e-6, closed=True)
    assert len(path.anchors) == 4 and all(a.kind == "corner" for a in path.anchors)
    assert deviation(path, dense) < 1e-6
    # A kept index is an anchor even where the curve is smooth.
    t = np.linspace(0.0, math.pi, 200)
    arc = np.column_stack([np.cos(t), np.sin(t)])
    kept = fit_polyline(arc, 1e-3, keep=[77])
    assert any(np.allclose(a.point, arc[77]) for a in kept.anchors)


def test_the_stored_form_round_trips() -> None:
    q = split_span(_quarter(), 0, 0.4)
    spec = CurveSpec.of(q)
    again = CurveSpec.model_validate_json(spec.model_dump_json()).path()
    assert _hausdorff(q, again) < 3e-5
    with pytest.raises(ValueError):
        BezierPath((Anchor((0.0, 0.0)),))
    with pytest.raises(ValueError):
        BezierPath((Anchor((0.0, 0.0)), Anchor((math.nan, 1.0))))


@settings(max_examples=40, deadline=None)
@given(
    t=st.floats(0.01, 0.99),
    ctrl=st.lists(st.floats(-5.0, 5.0), min_size=8, max_size=8),
)
def test_splitting_any_span_anywhere_keeps_the_curve(t: float, ctrl: list[float]) -> None:
    p = np.asarray(ctrl).reshape(4, 2)
    path = BezierPath(
        (
            Anchor(tuple(p[0]), handle_out=tuple(p[1] - p[0]), kind="corner"),
            Anchor(tuple(p[3]), handle_in=tuple(p[2] - p[3]), kind="corner"),
        )
    )
    split = split_span(path, 0, t)
    # The same polynomial: evaluate the halves at their reparametrised t.
    u = np.linspace(0.0, 1.0, 33)
    left = split.evaluate(0, u)
    right = split.evaluate(1, u)
    assert np.allclose(left, path.evaluate(0, u * t), atol=1e-9)
    assert np.allclose(right, path.evaluate(0, t + u * (1 - t)), atol=1e-9)
