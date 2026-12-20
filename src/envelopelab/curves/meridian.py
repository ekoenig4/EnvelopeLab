r"""Anchor profiles: an envelope meridian drawn as Bézier spans through its control points.

In an anchor profile (``profile_interpolation: anchors``, ADR-0079) the design's control
points are the anchors of a :class:`~envelopelab.curves.bezier.BezierPath`, mouth first,
and each carries its two tangent handles (:class:`ProfileHandle`, m, relative to the
point). Keeping the points where they were lets every tool that works on control points
(locks, point tables, soft selection, rows) work unchanged; the handles ride along.

Sampling
--------
The profile is sampled by arc length (:func:`anchor_points`): every span is evaluated
densely (:data:`DENSE_PER_SPAN` points at uniform :math:`t`), the polyline's cumulative
length is the arc-length parameter, and the even stations, with the anchors themselves
added so that a corner stays sharp, are interpolated on it. The chord error of the dense
polyline is below 1e-8 m for spans of envelope size (radius of curvature >= 0.5 m, span
<= 10 m), so the sampled tape length matches the curve's to better than 1e-7 relative.

Converting from a spline
------------------------
A parametric cubic spline through the control points with the chord-length parameter
:math:`u` (:meth:`~envelopelab.geometry.gore.MeridianProfile.from_control_points`) is a
cubic polynomial in :math:`u` on every span, so it is exactly a cubic Bézier span
[Farin]_: with :math:`h_i = u_{i+1} - u_i` and the spline's derivative
:math:`\mathbf{d}(u)`,

.. math::
    \mathbf{h}^+_i = \frac{h_i}{3}\,\mathbf{d}(u_i^+), \qquad
    \mathbf{h}^-_{i+1} = -\frac{h_i}{3}\,\mathbf{d}(u_{i+1}^-),

which :func:`spline_handles` returns: switching a spline profile to anchors draws the
same curve (to rounding). Straight segments are spans without handles.

Locks
-----
The constraint locks correct a profile by mapping its points, :math:`(r, z) \mapsto
F(r, z)`: scaling across, scaling up, or making it fuller. A handle is a small vector at
its anchor, so it maps with the Jacobian of :math:`F` there,
:math:`\mathbf{h} \mapsto J_F(\mathbf{p})\,\mathbf{h}` (:func:`scaled_handles`); both
handles of an anchor take the same matrix, so a smooth anchor stays smooth. For a linear
map this is exact.

References
----------
.. [Farin] G. Farin, *Curves and Surfaces for CAGD: A Practical Guide*, 5th ed., Morgan
   Kaufmann (2002), ch. 4 and 9.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.interpolate import CubicSpline

from envelopelab.curves.bezier import Anchor, BezierPath, NodeKind

FloatArray = npt.NDArray[np.float64]
Point = tuple[float, float]

#: Points per span when an anchor profile is measured (source: assumed; see the module
#: docstring for the chord error).
DENSE_PER_SPAN = 1024

#: A smooth anchor whose two sides turn by more than this is reported as a kink, rad
#: (0.1 degree; source: assumed, well above the rounding of stored handles).
KINK_ANGLE = math.radians(0.1)


@dataclass(frozen=True)
class ProfileHandle:
    """The tangent handles at one control point (``GoreSpec.profile_handles``).

    Attributes
    ----------
    handle_in, handle_out : (float, float)
        Handles towards the previous and the next point, relative to the point,
        (radius, height) m; (0, 0) is no handle.
    kind : {"smooth", "symmetric", "corner"}
        How the two handles are tied (:mod:`envelopelab.curves.bezier`).
    """

    handle_in: Point = (0.0, 0.0)
    handle_out: Point = (0.0, 0.0)
    kind: NodeKind = "smooth"


def _arrays(r: npt.ArrayLike, z: npt.ArrayLike) -> tuple[FloatArray, FloatArray]:
    r_arr = np.asarray(r, dtype=np.float64).reshape(-1)
    z_arr = np.asarray(z, dtype=np.float64).reshape(-1)
    if r_arr.shape != z_arr.shape or r_arr.size < 2:
        raise ValueError("an anchor profile needs at least two points of (radius, height)")
    return r_arr, z_arr


def anchor_path(r: npt.ArrayLike, z: npt.ArrayLike, handles: Sequence[ProfileHandle]) -> BezierPath:
    """The Bézier path through control points (radius, height m) with their handles.

    Raises
    ------
    ValueError
        When the number of handles differs from the number of points.
    """
    r_arr, z_arr = _arrays(r, z)
    if len(handles) != r_arr.size:
        raise ValueError(f"{r_arr.size} control points need {r_arr.size} handle pairs")
    anchors = []
    last = r_arr.size - 1
    for k, (a, b, h) in enumerate(zip(r_arr, z_arr, handles, strict=True)):
        anchors.append(
            Anchor(
                (float(a), float(b)),
                (0.0, 0.0) if k == 0 else h.handle_in,
                (0.0, 0.0) if k == last else h.handle_out,
                h.kind,
            )
        )
    return BezierPath(tuple(anchors))


def path_handles(path: BezierPath) -> tuple[FloatArray, FloatArray, list[ProfileHandle]]:
    """Control points (radius, height m) and handles of an open path."""
    if path.closed:
        raise ValueError("a profile is an open curve")
    pts = np.asarray([a.point for a in path.anchors], dtype=np.float64)
    handles = [ProfileHandle(a.handle_in, a.handle_out, a.kind) for a in path.anchors]
    return pts[:, 0].copy(), pts[:, 1].copy(), handles


def anchor_points(
    r: npt.ArrayLike,
    z: npt.ArrayLike,
    handles: Sequence[ProfileHandle],
    samples: int,
) -> tuple[FloatArray, FloatArray]:
    """The anchor profile sampled at ``samples`` even arc-length stations plus its
    anchors (module docstring), radius and height in m; radii below zero are clipped.

    Parameters
    ----------
    r, z : array_like
        Control-point radius and height, m, mouth first.
    handles : sequence of ProfileHandle
        One per control point.
    samples : int
        Number of even stations along the profile (at least 2).
    """
    path = anchor_path(r, z, handles)
    dense = path.sample(DENSE_PER_SPAN)
    steps = np.hypot(*np.diff(dense, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(steps)))
    if s[-1] <= 0.0:
        raise ValueError("the profile has no length")
    anchors_s = s[::DENSE_PER_SPAN]
    even = np.linspace(0.0, s[-1], max(int(samples), 2))
    gap = np.min(np.abs(even[:, None] - anchors_s[None, :]), axis=1)
    t = np.union1d(even[gap > 1e-6], anchors_s)
    # Coincident dense points (a span without length) would stall np.interp's abscissa.
    keep = np.concatenate(([True], steps > 0.0))
    radius = np.clip(np.interp(t, s[keep], dense[keep, 0]), 0.0, None)
    return radius, np.interp(t, s[keep], dense[keep, 1])


def spline_handles(r: npt.ArrayLike, z: npt.ArrayLike) -> list[ProfileHandle]:
    """Handles that draw the parametric cubic spline through the points exactly (module
    docstring): interior anchors are smooth, the ends corners. Two points: a straight
    span."""
    r_arr, z_arr = _arrays(r, z)
    if r_arr.size == 2:
        return linear_handles(2)
    u = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(r_arr), np.diff(z_arr)))))
    if np.any(np.diff(u) <= 0.0):
        raise ValueError("control points must be distinct")
    dr, dz = CubicSpline(u, r_arr).derivative(), CubicSpline(u, z_arr).derivative()
    n = r_arr.size
    out = []
    for k in range(n):
        hin: Point = (0.0, 0.0)
        hout: Point = (0.0, 0.0)
        if k > 0:
            h = float(u[k] - u[k - 1])
            # The derivative just before the knot: the spline is C2, so it is the same.
            hin = (-h / 3.0 * float(dr(u[k])), -h / 3.0 * float(dz(u[k])))
        if k < n - 1:
            h = float(u[k + 1] - u[k])
            hout = (h / 3.0 * float(dr(u[k])), h / 3.0 * float(dz(u[k])))
        out.append(ProfileHandle(hin, hout, "smooth" if 0 < k < n - 1 else "corner"))
    return out


def linear_handles(n: int) -> list[ProfileHandle]:
    """Handles of straight segments between ``n`` points: none, every anchor a corner."""
    return [ProfileHandle((0.0, 0.0), (0.0, 0.0), "corner") for _ in range(n)]


def scaled_handles(
    handles: Sequence[ProfileHandle], jr: npt.ArrayLike, jz: npt.ArrayLike
) -> list[ProfileHandle]:
    """Handles mapped by a diagonal Jacobian per anchor (module docstring, "Locks"):
    radius components times ``jr``, heights times ``jz`` (dimensionless, one per point or
    one for all)."""
    n = len(handles)
    a = np.broadcast_to(np.asarray(jr, dtype=np.float64), (n,))
    b = np.broadcast_to(np.asarray(jz, dtype=np.float64), (n,))
    return [
        ProfileHandle(
            (h.handle_in[0] * float(x), h.handle_in[1] * float(y)),
            (h.handle_out[0] * float(x), h.handle_out[1] * float(y)),
            h.kind,
        )
        for h, x, y in zip(handles, a, b, strict=True)
    ]


def _direction(path: BezierPath, k: int, at_start: bool) -> FloatArray | None:
    """Unit tangent of span ``k`` at its start (or end), pointing along the curve."""
    p = path.span(k)
    pts = p if at_start else p[::-1]
    for q in pts[1:]:
        d = q - pts[0]
        n = float(np.hypot(*d))
        if n > 1e-12:
            out: FloatArray = d / n if at_start else -d / n
            return out
    return None


def anchor_kinks(
    r: npt.ArrayLike, z: npt.ArrayLike, handles: Sequence[ProfileHandle]
) -> list[tuple[int, float]]:
    """Interior anchors set smooth or symmetric where the profile still turns by more
    than :data:`KINK_ANGLE` (e.g. a handle of zero length beside a curved span): their
    index and the turning angle, rad."""
    path = anchor_path(r, z, handles)
    out = []
    for k in range(1, len(path.anchors) - 1):
        if path.anchors[k].kind == "corner":
            continue
        before, after = _direction(path, k - 1, False), _direction(path, k, True)
        if before is None or after is None:
            continue
        turn = math.atan2(float(before[0] * after[1] - before[1] * after[0]), float(before @ after))
        if abs(turn) > KINK_ANGLE:
            out.append((k, abs(turn)))
    return out
