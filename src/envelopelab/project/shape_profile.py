"""Editing a revolved shape's profile by hand: moving, scaling and inserting its points,
and placing its horizontal splits on the drawn curve.

A revolved shape (:class:`envelopelab.project.shapes.RevolvedShape`) is the profile
:math:`p_k = (\\rho_k, \\zeta_k)` (m, base first) spun about its axis. These functions
change the points as the visual profile editor does, and keep the profile one the shape
accepts:

* the base point stays on the base circle, :math:`\\zeta_0 = 0`;
* a profile that ends on the axis (:math:`\\rho_{n-1} = 0`, a point or a cap) keeps
  its last point there;
* every other point keeps at least :data:`MIN_RADIUS` from the axis.

The moves and scales are those of the envelope's profile editor
(:mod:`envelopelab.geometry.profile_editing`, soft selection included).

Horizontal splits are fractions :math:`f` of the skin meridian's arc length :math:`S`
from the base circle to the tip (or the edge of a centred cap): split :math:`i` lies at
arc length :math:`f_i S` (:func:`envelopelab.features.primitives.split_heights`).
:func:`split_points` gives where they lie on the curve and :func:`split_fraction_at` the
fraction of the curve point nearest a picked point.

Concave parts (ADR-0075, :func:`concave_parts`): along the skin meridian, parametrised
by arc length :math:`s`, the tangent turns at the rate

.. math:: \\kappa(s) = \\frac{d\\theta}{ds}, \\qquad
    \\theta = \\operatorname{atan2}(\\zeta', \\rho'),

positive where the meridian turns towards the axis (a ball, a dome: convex) and negative
where it turns away from it (the neck between a stalk and a ball): there the surface is
saddle-shaped, curved inwards along the meridian, and its gores are hard to sew. The
turning angle is smoothed over :data:`CONCAVE_WINDOW` of the length (the sampled curve's
second derivative is noisy); a concave part is a run where :math:`\\kappa < -1/S` (a bend
sharper than a circle as large as the meridian is long) turning by at least
:data:`MIN_CONCAVE_BEND` in all. Each is reported by where it starts, its sharpest point
and where it ends, so a split can be put exactly there (:func:`snap_split_fraction`).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np

from envelopelab.curves import BezierPath, CurveSpec
from envelopelab.curves.bezier import Anchor
from envelopelab.features.primitives import Placement, Revolved
from envelopelab.geometry import profile_editing
from envelopelab.geometry.profile_editing import Falloff, FloatArray
from envelopelab.project.shapes import RevolvedShape, to_primitive

#: Least distance of a profile point (other than an end on the axis) from the axis, m
#: (source: assumed; a point dragged onto the axis would close the skin there).
MIN_RADIUS = 1e-3
#: Splits stay this fraction of the arc length away from the base, the tip and each
#: other (source: assumed; keeps every tier a sewable band while dragging).
SPLIT_MARGIN = 0.02

#: Window the meridian's turning angle is smoothed over to find its concave parts, as a
#: fraction of the arc length (source: assumed; wider than the sampling noise of the
#: drawn curve, narrower than a neck).
CONCAVE_WINDOW = 0.01
#: Least total bend of a concave part, deg (source: assumed; smaller bends sew flat).
MIN_CONCAVE_BEND = 5.0
#: A split dragged this close to a concave part's start, sharpest point or end snaps onto
#: it, as a fraction of the arc length (source: assumed).
CONCAVE_SNAP = 0.01

Profile = list[tuple[float, float]]


@dataclass(frozen=True)
class ProfilePoint:
    """A point of the skin meridian: its split fraction (dimensionless, of the arc length
    from the base circle) and its radius and height, m."""

    fraction: float
    rho: float
    zeta: float


@dataclass(frozen=True)
class ConcavePart:
    """A stretch of the meridian that curves away from the axis (module docstring).

    Attributes
    ----------
    start, sharpest, end : ProfilePoint
        Where it starts (from the base), its most sharply curved point and where it ends.
    bend : float
        Total turn of the meridian over it, deg.
    radius : float
        Radius of curvature at its sharpest point, m.
    outline : ndarray of shape (n, 2)
        The meridian over it, :math:`(\\rho, \\zeta)`, m (to draw it).
    """

    start: ProfilePoint
    sharpest: ProfilePoint
    end: ProfilePoint
    bend: float
    radius: float
    outline: FloatArray = field(default_factory=lambda: np.zeros((0, 2)), compare=False)

    def points(self) -> tuple[ProfilePoint, ProfilePoint, ProfilePoint]:
        """Its start, sharpest point and end."""
        return self.start, self.sharpest, self.end


def _arrays(profile: Sequence[tuple[float, float]]) -> tuple[FloatArray, FloatArray]:
    pts = np.asarray(profile, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 2:
        raise ValueError("a profile needs at least two points")
    return pts[:, 0].copy(), pts[:, 1].copy()


def _keep_valid(r: FloatArray, z: FloatArray, on_axis: bool) -> Profile:
    """The rules of the module docstring applied to new radii and heights, m."""
    r = np.maximum(r, MIN_RADIUS)
    z = z.copy()
    z[0] = 0.0
    if on_axis:
        r[-1] = 0.0
    return [(float(a), float(b)) for a, b in zip(r, z, strict=True)]


def move_profile_points(
    profile: Sequence[tuple[float, float]],
    selected: Sequence[int],
    d_rho: float,
    d_zeta: float,
    radius: float = 0.0,
    falloff: Falloff = "smooth",
) -> Profile:
    """Move the selected points by :math:`(\\Delta\\rho, \\Delta\\zeta)`, with soft selection.

    Parameters
    ----------
    profile : sequence of (float, float)
        Profile points :math:`(\\rho, \\zeta)`, m, base first.
    selected : sequence of int
        Indices of the points that move fully.
    d_rho, d_zeta : float
        Move away from the axis and up, m.
    radius : float
        Soft-selection radius along the control polygon, m (0: only the selection).
    falloff : Falloff
        Soft-selection falloff (:func:`envelopelab.geometry.profile_editing.falloff_weight`).

    Returns
    -------
    list of (float, float)
        New profile points, m, kept valid (module docstring).
    """
    r, z = _arrays(profile)
    on_axis = r[-1] == 0.0
    nr, nz = profile_editing.move_points(r, z, selected, d_rho, d_zeta, radius, falloff)
    return _keep_valid(nr, nz, on_axis)


def scale_profile(
    profile: Sequence[tuple[float, float]],
    factor_rho: float,
    factor_zeta: float,
    selected: Sequence[int] = (),
    radius: float = 0.0,
    falloff: Falloff = "smooth",
) -> Profile:
    """Scale the profile, or part of it, by :math:`(s_\\rho, s_\\zeta)`.

    With no selection the whole shape is scaled about the centre of its base
    (:math:`\\rho' = s_\\rho \\rho`, :math:`\\zeta' = s_\\zeta \\zeta`), so it stays on
    its base point and grows (or shrinks) in proportion when both factors are equal.
    With a selection only those points are scaled, about their centroid (e.g. a larger
    ball on top of a stalk), with soft selection.

    Parameters
    ----------
    profile : sequence of (float, float)
        Profile points :math:`(\\rho, \\zeta)`, m, base first.
    factor_rho, factor_zeta : float
        Scale factors across (radius) and up (height), dimensionless, finite and positive.
    selected : sequence of int
        Points to scale (empty: all of them, about the base centre).
    radius : float
        Soft-selection radius along the control polygon, m.
    falloff : Falloff
        Soft-selection falloff.

    Returns
    -------
    list of (float, float)
        New profile points, m, kept valid (module docstring).

    Raises
    ------
    ValueError
        For a factor that is not finite and positive.
    """
    if (
        not (np.isfinite(factor_rho) and np.isfinite(factor_zeta))
        or min(factor_rho, factor_zeta) <= 0.0
    ):
        raise ValueError("scale factors must be finite and positive")
    r, z = _arrays(profile)
    on_axis = r[-1] == 0.0
    if selected:
        nr, nz = profile_editing.scale_points(
            r, z, selected, factor_rho, factor_zeta, None, radius, falloff
        )
    else:
        nr, nz = factor_rho * r, factor_zeta * z
    return _keep_valid(nr, nz, on_axis)


def insert_profile_point(
    profile: Sequence[tuple[float, float]], rho: float, zeta: float
) -> tuple[Profile, int]:
    """Insert a point at :math:`(\\rho, \\zeta)` (m) into the nearest side of the control
    polygon.

    Returns
    -------
    (list of (float, float), int)
        New profile points, m, and the new point's index (never 0: the base stays first).
    """
    r, z = _arrays(profile)
    a = np.column_stack([r[:-1], z[:-1]])
    b = np.column_stack([r[1:], z[1:]])
    p = np.array([rho, zeta], dtype=np.float64)
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", p - a, ab) / np.einsum("ij,ij->i", ab, ab), 0.0, 1.0)
    d = np.linalg.norm(a + t[:, None] * ab - p, axis=1)
    k = int(np.argmin(d)) + 1
    out = [(float(x), float(y)) for x, y in zip(r, z, strict=True)]
    out.insert(k, (max(float(rho), MIN_RADIUS), float(zeta)))
    return out, k


def remove_profile_point(profile: Sequence[tuple[float, float]], index: int) -> Profile:
    """The profile without point ``index``.

    Raises
    ------
    ValueError
        For the base point, or a profile of only two points (it needs at least two).
    """
    pts = [(float(a), float(b)) for a, b in profile]
    if not 0 < index < len(pts):
        raise ValueError("the base point stays (it is where the shape meets the envelope)")
    if len(pts) <= 2:
        raise ValueError("a profile needs at least two points")
    del pts[index]
    return pts


def profile_curve(
    profile: Sequence[tuple[float, float]], smooth: bool = True, count: int = 401
) -> FloatArray:
    """The curve a revolved shape's profile draws, base to tip, for showing it.

    It is the shape's own meridian without a cap (:meth:`envelopelab.features.
    primitives.Revolved.meridian`): a cubic spline through the points in their chord
    length when ``smooth`` (and there are more than two), else the straight control
    polygon.

    Parameters
    ----------
    profile : sequence of (float, float)
        Profile points :math:`(\\rho, \\zeta)`, m, base first.
    smooth : bool
        Spline through the points (True) or straight segments.
    count : int
        Number of curve points.

    Returns
    -------
    ndarray of shape (count, 2)
        Curve points :math:`(\\rho, \\zeta)`, m.
    """
    points = tuple((float(r), float(z)) for r, z in profile)
    shape = Revolved("profile", Placement(gore=1, tape_position=1.0), points, smooth=smooth)
    rho, zeta = shape.meridian(count)
    out: FloatArray = np.column_stack([rho, zeta])
    return out


def _skin_meridian(spec: RevolvedShape) -> tuple[FloatArray, FloatArray]:
    """The skin meridian the splits are measured on (to the tip or the centred cap), m,
    and its arc length from the base circle, m."""
    prim = to_primitive(spec)
    if not isinstance(prim, Revolved):
        raise TypeError(f"{spec.name!r} is not a revolved shape")
    rho, zeta = prim.meridian()
    pts = np.column_stack([rho, zeta])
    arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    return pts, arc


def split_points(spec: RevolvedShape) -> FloatArray:
    """Where the shape's horizontal splits lie on its profile curve.

    Returns
    -------
    ndarray of shape (k, 2)
        :math:`(\\rho, \\zeta)` of each split, m, base first.
    """
    pts, arc = _skin_meridian(spec)
    s = np.asarray(spec.splits, dtype=np.float64) * arc[-1]
    out: FloatArray = np.column_stack([np.interp(s, arc, pts[:, 0]), np.interp(s, arc, pts[:, 1])])
    return out


def split_fraction_at(spec: RevolvedShape, rho: float, zeta: float) -> float:
    """The split fraction of the profile-curve point nearest :math:`(\\rho, \\zeta)` (m).

    Returns
    -------
    float
        Arc length from the base circle to that point over the whole arc length,
        dimensionless, kept within [:data:`SPLIT_MARGIN`, 1 - :data:`SPLIT_MARGIN`].
    """
    pts, arc = _skin_meridian(spec)
    i = int(np.argmin(np.hypot(pts[:, 0] - rho, pts[:, 1] - zeta)))
    f = float(arc[i] / arc[-1])
    return min(max(f, SPLIT_MARGIN), 1.0 - SPLIT_MARGIN)


def move_split(splits: Sequence[float], index: int, fraction: float) -> list[float]:
    """Splits with split ``index`` moved to ``fraction`` (dimensionless), kept in order
    between its neighbours with :data:`SPLIT_MARGIN` to spare.

    Raises
    ------
    IndexError
        For a split that does not exist.
    """
    out = [float(f) for f in splits]
    if not 0 <= index < len(out):
        raise IndexError(f"no split {index}")
    lo = (out[index - 1] if index > 0 else 0.0) + SPLIT_MARGIN
    hi = (out[index + 1] if index + 1 < len(out) else 1.0) - SPLIT_MARGIN
    out[index] = min(max(float(fraction), lo), hi)
    return out


def meridian_curvature(spec: RevolvedShape) -> tuple[FloatArray, FloatArray, FloatArray]:
    """The skin meridian resampled evenly along its arc length, and its curvature.

    Returns
    -------
    s : ndarray
        Arc length from the base circle, m.
    points : ndarray of shape (n, 2)
        :math:`(\\rho, \\zeta)` there, m.
    kappa : ndarray
        Curvature :math:`d\\theta/ds`, 1/m: positive turning towards the axis (convex),
        negative away from it (concave), smoothed over :data:`CONCAVE_WINDOW` of the
        length.
    """
    pts, arc = _skin_meridian(spec)
    length = float(arc[-1])
    n = 2001
    s = np.linspace(0.0, length, n)
    xy = np.column_stack([np.interp(s, arc, pts[:, 0]), np.interp(s, arc, pts[:, 1])])
    d = np.diff(xy, axis=0)
    theta = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    # Smooth the turning angle (a moving average over the window), then differentiate.
    w = max(3, int(round(CONCAVE_WINDOW * n)) | 1)
    pad = np.pad(theta, (w // 2, w // 2), mode="edge")
    smooth = np.convolve(pad, np.ones(w) / w, mode="valid")
    mid = 0.5 * (s[1:] + s[:-1])
    kappa: FloatArray = np.interp(s, mid, np.gradient(smooth, mid))
    return s, xy, kappa


def concave_parts(spec: RevolvedShape) -> list[ConcavePart]:
    """The concave parts of a revolved shape's skin meridian, base first (module
    docstring): where each starts, its sharpest point and where it ends, with their split
    fractions and coordinates, its total bend and its tightest radius of curvature."""
    s, xy, kappa = meridian_curvature(spec)
    length = float(s[-1])
    if length <= 0.0:
        return []
    concave = kappa < -1.0 / length
    out: list[ConcavePart] = []
    k = 0
    n = len(s)
    while k < n:
        if not concave[k]:
            k += 1
            continue
        j = k
        while j + 1 < n and concave[j + 1]:
            j += 1
        bend = -float(np.trapezoid(kappa[k : j + 1], s[k : j + 1])) if j > k else 0.0
        if math.degrees(bend) >= MIN_CONCAVE_BEND:
            m = k + int(np.argmin(kappa[k : j + 1]))

            def point(i: int) -> ProfilePoint:
                return ProfilePoint(float(s[i] / length), float(xy[i, 0]), float(xy[i, 1]))

            out.append(
                ConcavePart(
                    point(k),
                    point(m),
                    point(j),
                    math.degrees(bend),
                    float(-1.0 / kappa[m]),
                    xy[k : j + 1].copy(),
                )
            )
        k = j + 1
    return out


def snap_split_fraction(
    spec: RevolvedShape, fraction: float, tolerance: float = CONCAVE_SNAP
) -> float:
    """``fraction`` moved onto the nearest start, sharpest point or end of a concave part
    within ``tolerance`` (fractions of the arc length), else as it is."""
    best, gap = float(fraction), float(tolerance)
    for part in concave_parts(spec):
        for p in part.points():
            if abs(p.fraction - fraction) <= gap:
                best, gap = p.fraction, abs(p.fraction - fraction)
    return best


# -- anchor curves (ADR-0077) ------------------------------------------------------------

#: Default tolerance of converting a point profile to anchors, m (source: assumed; the
#: geometry tolerance of AGENTS.md).
CURVE_TOLERANCE = 1e-3
#: Points a curve is written back as when a shape goes back to a point profile (source:
#: assumed; enough for the spline through them to follow the curve within a millimetre on
#: shapes a few metres tall).
POINTS_FROM_CURVE = 41


def profile_to_curve(spec: RevolvedShape, tolerance: float = CURVE_TOLERANCE) -> CurveSpec:
    """The shape's profile (base to tip, the whole of it: not cut at a cap) as anchors and
    handles within ``tolerance`` (m, :func:`envelopelab.curves.fit_polyline`). The base
    anchor stays on the base circle and a tip on the axis stays there."""
    from envelopelab.curves import fit_polyline

    prim = to_primitive(spec.model_copy(update={"curve": None}))
    if not isinstance(prim, Revolved):
        raise TypeError(f"{spec.name!r} is not a revolved shape")
    rho, zeta = prim._full_meridian(2001)
    pts = np.column_stack([rho, zeta])
    pts[0] = spec.profile[0]
    pts[-1] = spec.profile[-1]
    # A straight profile (two points, or smooth off) keeps its corners.
    keep = list(range(len(spec.profile))) if not spec.smooth else []
    if keep:
        chord = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        given = np.asarray(spec.profile, dtype=np.float64)
        gaps = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(given, axis=0), axis=1))])
        keep = [int(np.argmin(np.abs(chord - g / gaps[-1] * chord[-1]))) for g in gaps]
    path = constrain_curve(
        fit_polyline(pts, tolerance, keep=keep), on_axis=spec.profile[-1][0] <= 0.0
    )
    return CurveSpec.of(path)


def curve_to_points(spec: RevolvedShape, count: int = POINTS_FROM_CURVE) -> Profile:
    """The shape's curve written back as ``count`` profile points (a smooth spline
    through them follows it; base first, the tip on the axis where the curve's is)."""
    if spec.curve is None:
        return [(float(r), float(z)) for r, z in spec.profile]
    pts = spec.curve.path().sample(64)
    arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    t = np.linspace(0.0, arc[-1], count)
    out = np.column_stack([np.interp(t, arc, pts[:, 0]), np.interp(t, arc, pts[:, 1])])
    out[0] = pts[0]
    out[-1] = pts[-1]
    r, z = out[:, 0], out[:, 1]
    return _keep_valid(r, z, bool(pts[-1, 0] <= 0.0))


def constrain_curve(path: BezierPath, on_axis: bool) -> BezierPath:
    """A revolved profile's rules on a curve: the first anchor on the base circle
    (:math:`\\zeta = 0`), every anchor at least :data:`MIN_RADIUS` from the axis except a
    last one on it, which stays on it (``on_axis``)."""
    from dataclasses import replace as dc_replace

    anchors = list(path.anchors)
    n = len(anchors)
    for i, a in enumerate(anchors):
        x, y = a.point
        if i == 0:
            y = 0.0
        if i == n - 1 and on_axis:
            x = 0.0
        else:
            x = max(x, MIN_RADIUS)
        anchors[i] = dc_replace(a, point=(x, y))
    return BezierPath(tuple(anchors), path.closed)


# -- basic shapes (ADR-0078) ------------------------------------------------------------

ProfileShape = Literal["circle", "ellipse", "triangle", "rectangle", "teardrop"]
TopShape = Literal["ball", "ellipse", "cone", "flat"]
#: The whole-profile shapes, as the dialog names them.
PROFILE_SHAPES: dict[str, str] = {
    "circle": "Circle (ball)",
    "ellipse": "Ellipse (ellipsoid)",
    "triangle": "Triangle (cone)",
    "rectangle": "Rectangle (cylinder, flat top)",
    "teardrop": "Teardrop (ball to a point)",
}
#: The shapes that can close a profile from an anchor up to the axis.
TOP_SHAPES: dict[str, str] = {
    "ball": "Ball (circle)",
    "ellipse": "Ellipsoid",
    "cone": "Cone (to a point)",
    "flat": "Flat top",
}


def _ball(
    r0: float, z0: float, radius: float, top: float | None = None, height: float | None = None
) -> list[Anchor]:
    """A circular (or, with ``height``, elliptical) arc from the point ``(r0, z0)`` (m)
    out and round to the axis, centred on the axis (``height``: of the ellipsoid above
    ``z0``, m). ``top`` (deg): stop at that angle instead of 90° (a teardrop's tangent
    point)."""
    from envelopelab.curves.shapes import arc

    if not 0.0 < r0 < radius:
        raise ValueError(
            f"the ball must be wider than where it starts: diameter more than {2 * r0:.3f} m"
        )
    q = r0 / radius
    if height is None:
        c = radius
    else:
        c = height / (1.0 + math.sqrt(1.0 - q * q))
    zc = z0 + c * math.sqrt(1.0 - q * q)
    start = math.degrees(math.atan2(-math.sqrt(1.0 - q * q), q))
    return arc((0.0, zc), radius, start, 90.0 if top is None else top, radius_y=c)


def profile_from_shape(
    kind: ProfileShape,
    width: float,
    height: float = 0.0,
    opening: float = 0.0,
) -> CurveSpec:
    """A whole revolved profile from a basic shape, base on the base circle and tip on
    the axis (all m):

    * ``circle``: a ball of diameter ``width`` on an opening of diameter ``opening``;
    * ``ellipse``: an ellipsoid ``width`` wide and ``height`` tall above its opening;
    * ``triangle``: a cone of base diameter ``width`` and ``height``;
    * ``rectangle``: a cylinder of diameter ``width`` and ``height`` with a flat top;
    * ``teardrop``: a ball of diameter ``width`` on an opening of diameter ``opening``,
      drawn by straight tangents to a point ``height`` above the base.

    Raises
    ------
    ValueError
        For sizes the shape cannot take (the message says which).
    """
    from envelopelab.curves.shapes import join, line

    if not width > 0.0:
        raise ValueError("the shape needs a positive width")
    r = 0.5 * width
    if kind in ("triangle", "rectangle"):
        if not height > 0.0:
            raise ValueError("the shape needs a positive height")
        pts = (
            [(r, 0.0), (0.0, height)]
            if kind == "triangle"
            else [(r, 0.0), (r, height), (0.0, height)]
        )
        return CurveSpec.of(BezierPath(tuple(line(pts))))
    b = 0.5 * opening
    if not 0.0 < b < r:
        raise ValueError("the opening must be narrower than the shape and not zero")
    if kind == "circle":
        return CurveSpec.of(BezierPath(tuple(_ball(b, 0.0, r))))
    if kind == "ellipse":
        if not height > 0.0:
            raise ValueError("the ellipsoid needs a positive height")
        return CurveSpec.of(BezierPath(tuple(_ball(b, 0.0, r, height=height))))
    if kind == "teardrop":
        zc = math.sqrt(r * r - b * b)
        reach = height - zc
        if not reach > r * 1.0001:
            raise ValueError(f"the point must lie above the ball: height more than {zc + r:.3f} m")
        beta = math.degrees(math.asin(r / reach))  # where the tangent from the point touches
        ball = _ball(b, 0.0, r, top=beta)
        tangent = ball[-1].point
        return CurveSpec.of(BezierPath(tuple(join(ball, line([tangent, (0.0, height)])))))
    raise ValueError(f"unknown shape {kind!r}")


def shape_top(
    path: BezierPath, index: int, kind: TopShape, width: float = 0.0, height: float = 0.0
) -> BezierPath:
    """``path`` with everything after anchor ``index`` replaced by a shape that closes
    it on the axis (all m): a ``ball`` of diameter ``width``, an ``ellipse``-oid ``width``
    wide and ``height`` tall above the anchor, a ``cone`` to a point ``height`` above it,
    or a ``flat`` top. The anchor becomes a corner.

    Raises
    ------
    ValueError
        For an anchor on the axis or sizes the shape cannot take.
    """
    from envelopelab.curves.shapes import join, line

    a = path.anchors[index]
    r0, z0 = a.point
    if r0 <= MIN_RADIUS:
        raise ValueError("pick an anchor away from the axis to put a top on")
    if kind == "flat":
        piece = line([(r0, z0), (0.0, z0)])
    elif kind == "cone":
        if not height > 0.0:
            raise ValueError("the cone needs a positive height")
        piece = line([(r0, z0), (0.0, z0 + height)])
    elif kind in ("ball", "ellipse"):
        if kind == "ellipse" and not height > 0.0:
            raise ValueError("the ellipsoid needs a positive height")
        piece = _ball(r0, z0, 0.5 * width, height=height if kind == "ellipse" else None)
        piece[0] = replace(piece[0], point=(r0, z0))
    else:
        raise ValueError(f"unknown top {kind!r}")
    keep = list(path.anchors[:index]) + [replace(a, handle_out=(0.0, 0.0), kind="corner")]
    return BezierPath(tuple(join(keep, piece)), path.closed)


def shape_span(
    path: BezierPath,
    k: int,
    kind: Literal["line", "arc"],
    radius: float = 0.0,
    outward: bool = True,
) -> BezierPath:
    """``path`` with span ``k`` made a straight ``line`` or a circular ``arc`` of
    ``radius`` (m) through its two anchors, bulging away from the axis (``outward``) or
    towards it. Its two anchors become corners.

    Raises
    ------
    ValueError
        For an arc radius under half the span's chord.
    """
    from envelopelab.curves.shapes import arc

    n = len(path.anchors)
    a, b = path.anchors[k], path.anchors[(k + 1) % n]
    anchors = list(path.anchors)
    if kind == "line":
        anchors[k] = replace(a, handle_out=(0.0, 0.0), kind="corner")
        anchors[(k + 1) % n] = replace(b, handle_in=(0.0, 0.0), kind="corner")
        return BezierPath(tuple(anchors), path.closed)
    pa, pb = np.asarray(a.point), np.asarray(b.point)
    chord = pb - pa
    c = float(np.linalg.norm(chord))
    if not radius >= 0.5 * c * (1.0 - 1e-9):
        raise ValueError(f"the arc radius must be at least half the span: {0.5 * c:.3f} m")
    normal = np.array([-chord[1], chord[0]]) / c
    if normal[0] < 0.0 or (abs(normal[0]) < 1e-12 and normal[1] < 0.0):
        normal = -normal  # pointing away from the axis (or up)
    side = normal if outward else -normal
    mid = 0.5 * (pa + pb)
    centre = mid - side * math.sqrt(max(radius * radius - 0.25 * c * c, 0.0))
    t0 = math.degrees(math.atan2(pa[1] - centre[1], pa[0] - centre[0]))
    t1 = math.degrees(math.atan2(pb[1] - centre[1], pb[0] - centre[0]))
    turn = (t1 - t0 + 180.0) % 360.0 - 180.0  # the short way round
    probe = math.radians(t0 + 0.5 * turn)
    bulge = np.array([math.cos(probe), math.sin(probe)]) * radius + centre - mid
    if float(bulge @ side) < 0.0:
        turn = turn - 360.0 if turn > 0 else turn + 360.0  # the long way, through the bulge
    piece = arc((float(centre[0]), float(centre[1])), radius, t0, t0 + turn)
    first = replace(a, handle_out=piece[0].handle_out, kind="corner")
    last = replace(b, handle_in=piece[-1].handle_in, kind="corner")
    middle = piece[1:-1]
    if (k + 1) % n == 0 and path.closed:
        anchors[k] = first
        anchors[0] = last
        anchors[k + 1 : k + 1] = middle
    else:
        anchors[k : k + 2] = [first, *middle, last]
    return BezierPath(tuple(anchors), path.closed)


def profile_sizes(spec: RevolvedShape) -> dict[str, float]:
    """The shape's sizes as the basic-shape dialog takes them (m): its widest diameter,
    its height, the diameter of its opening, and half its height (an arc radius to start
    from)."""
    prim = to_primitive(spec)
    if not isinstance(prim, Revolved):
        raise TypeError(f"{spec.name!r} is not a revolved shape")
    rho, zeta = prim.meridian()
    return {
        "width": round(2.0 * float(np.max(rho)), 3),
        "height": round(float(np.max(zeta)), 3),
        "opening": round(2.0 * float(rho[0]), 3),
        "radius": round(0.5 * float(np.max(zeta)), 3),
    }
