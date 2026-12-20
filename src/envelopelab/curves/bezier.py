r"""Bézier paths: anchors with tangent handles, their evaluation and their edits.

A path is a sequence of anchors :math:`A_k` (m), each with an incoming and an outgoing
handle stored relative to it, :math:`\mathbf{h}^-_k, \mathbf{h}^+_k` (m). The span from
:math:`A_k` to :math:`A_{k+1}` (and, for a closed path, from the last anchor back to the
first) is the cubic Bézier curve with control points

.. math::
    P_0 = A_k,\quad P_1 = A_k + \mathbf{h}^+_k,\quad
    P_2 = A_{k+1} + \mathbf{h}^-_{k+1},\quad P_3 = A_{k+1},

.. math::
    B(t) = (1-t)^3 P_0 + 3(1-t)^2 t P_1 + 3(1-t) t^2 P_2 + t^3 P_3,
    \qquad 0 \le t \le 1 .

The curve passes through every anchor and leaves it along its outgoing handle, so a
handle sets the direction and the fullness of the curve on its side; a span whose two
handles are zero is straight. An anchor is

* ``smooth``: its handles stay on one line through it (the curve has a continuous
  tangent, G1), each with its own length;
* ``symmetric``: on one line and equally long (also continuous speed, C1);
* ``corner``: independent (a kink).

Edits return a new path and keep each anchor's kind: moving an anchor carries its
handles; moving a handle of a smooth anchor turns the other one with it (keeping its
length; a symmetric anchor's also takes the same length). Inserting an anchor splits a
span by de Casteljau's construction, so the curve does not change [Farin]_. Moving
several anchors uses the soft selection of :mod:`envelopelab.geometry.profile_editing`
with distances measured along the curve.

Sampling and curvature are exact per span: points at uniform :math:`t`, and the
curvature :math:`\kappa = (x' y'' - y' x'') / (x'^2 + y'^2)^{3/2}` (1/m) from the
analytic derivatives. Valid for any finite control points; a span whose control points
all coincide has no direction (its curvature is reported as 0).

References
----------
.. [Farin] G. Farin, *Curves and Surfaces for CAGD: A Practical Guide*, 5th ed., Morgan
   Kaufmann (2002), ch. 4-5.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal, cast

import numpy as np
import numpy.typing as npt

from envelopelab.geometry.profile_editing import Falloff, falloff_weight

FloatArray = npt.NDArray[np.float64]
NodeKind = Literal["smooth", "symmetric", "corner"]
NODE_KINDS: tuple[NodeKind, ...] = ("smooth", "symmetric", "corner")

#: Samples per span when a path is drawn or measured (source: assumed; the chord error of
#: a span with a 1 m radius of curvature 0.25 m long is below 1 um at this count).
SAMPLES_PER_SPAN = 64

Point = tuple[float, float]


def _vec(p: Sequence[float]) -> FloatArray:
    return np.asarray(p, dtype=np.float64).reshape(2)


def _tup(v: npt.ArrayLike) -> Point:
    a = np.asarray(v, dtype=np.float64).reshape(2)
    return (float(a[0]), float(a[1]))


@dataclass(frozen=True)
class Anchor:
    """A point the curve passes through, with its tangent handles.

    Attributes
    ----------
    point : (float, float)
        Where the curve passes, m.
    handle_in, handle_out : (float, float)
        The incoming and outgoing handles relative to ``point``, m ((0, 0): none, the
        curve leaves the anchor towards the next control point).
    kind : {"smooth", "symmetric", "corner"}
        How the two handles are tied (module docstring).
    """

    point: Point
    handle_in: Point = (0.0, 0.0)
    handle_out: Point = (0.0, 0.0)
    kind: NodeKind = "smooth"

    def moved(self, d: Sequence[float]) -> Anchor:
        """The anchor moved by ``d`` (m), handles with it."""
        return replace(self, point=_tup(_vec(self.point) + _vec(d)))


@dataclass(frozen=True)
class BezierPath:
    """A curve of cubic Bézier spans through ``anchors`` (module docstring); ``closed``
    adds the span from the last anchor back to the first."""

    anchors: tuple[Anchor, ...]
    closed: bool = False

    def __post_init__(self) -> None:
        if len(self.anchors) < (3 if self.closed else 2):
            raise ValueError(
                f"a {'closed' if self.closed else 'open'} curve needs at least "
                f"{3 if self.closed else 2} anchors"
            )
        for a in self.anchors:
            if a.kind not in NODE_KINDS:
                raise ValueError(f"unknown anchor kind {a.kind!r}")
            if not all(math.isfinite(v) for v in (*a.point, *a.handle_in, *a.handle_out)):
                raise ValueError("anchor coordinates must be finite numbers")

    # -- structure -------------------------------------------------------------------
    @property
    def spans(self) -> int:
        """Number of spans."""
        return len(self.anchors) if self.closed else len(self.anchors) - 1

    def span(self, k: int) -> FloatArray:
        """Control points of span ``k`` (4 x 2, m)."""
        a = self.anchors[k]
        b = self.anchors[(k + 1) % len(self.anchors)]
        p0, p3 = _vec(a.point), _vec(b.point)
        out: FloatArray = np.vstack([p0, p0 + _vec(a.handle_out), p3 + _vec(b.handle_in), p3])
        return out

    def is_straight(self, k: int) -> bool:
        """Whether span ``k`` is a straight line (both handles zero)."""
        a, b = self.anchors[k], self.anchors[(k + 1) % len(self.anchors)]
        return not any(a.handle_out) and not any(b.handle_in)

    @property
    def points(self) -> FloatArray:
        """The anchor points (n x 2, m)."""
        out: FloatArray = np.asarray([a.point for a in self.anchors], dtype=np.float64)
        return out

    # -- evaluation ------------------------------------------------------------------
    def evaluate(self, k: int, t: npt.ArrayLike) -> FloatArray:
        """Points of span ``k`` at parameters ``t`` in [0, 1] (n x 2, m)."""
        p = self.span(k)
        u = np.asarray(t, dtype=np.float64).reshape(-1, 1)
        v = 1.0 - u
        out: FloatArray = v**3 * p[0] + 3 * v**2 * u * p[1] + 3 * v * u**2 * p[2] + u**3 * p[3]
        return out

    def derivative(self, k: int, t: npt.ArrayLike, order: int = 1) -> FloatArray:
        """First or second derivative of span ``k`` with respect to ``t`` (n x 2, m)."""
        p = self.span(k)
        u = np.asarray(t, dtype=np.float64).reshape(-1, 1)
        if order == 1:
            out: FloatArray = 3 * (
                (1 - u) ** 2 * (p[1] - p[0])
                + 2 * (1 - u) * u * (p[2] - p[1])
                + u**2 * (p[3] - p[2])
            )
            return out
        if order == 2:
            out = 6 * ((1 - u) * (p[2] - 2 * p[1] + p[0]) + u * (p[3] - 2 * p[2] + p[1]))
            return cast(FloatArray, out)
        raise ValueError("order must be 1 or 2")

    def sample(self, per_span: int = SAMPLES_PER_SPAN) -> FloatArray:
        """The curve as a polyline (m): ``per_span`` points per span at uniform ``t``,
        every anchor included once; a closed path does not repeat its first point."""
        t = np.linspace(0.0, 1.0, per_span + 1)[:-1]
        parts = [self.evaluate(k, t) for k in range(self.spans)]
        if not self.closed:
            parts.append(np.asarray([self.anchors[-1].point], dtype=np.float64))
        out: FloatArray = np.vstack(parts)
        return out

    def sample_params(self, per_span: int = SAMPLES_PER_SPAN) -> tuple[FloatArray, FloatArray]:
        """:meth:`sample` and, for every point, its span index plus ``t`` (a float
        ``k + t``)."""
        t = np.linspace(0.0, 1.0, per_span + 1)[:-1]
        params = [k + t for k in range(self.spans)]
        if not self.closed:
            params.append(np.array([float(self.spans)]))
        return self.sample(per_span), np.concatenate(params)

    def length(self, per_span: int = SAMPLES_PER_SPAN) -> float:
        """Arc length of the curve, m (summed over the sampled polyline)."""
        pts = self.sample(per_span)
        if self.closed:
            pts = np.vstack([pts, pts[:1]])
        return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())

    def curvature(self, per_span: int = SAMPLES_PER_SPAN) -> FloatArray:
        """Curvature at the :meth:`sample` points, 1/m: positive turning anticlockwise."""
        t = np.linspace(0.0, 1.0, per_span + 1)[:-1]
        ks = list(range(self.spans))
        out = []
        for k in ks:
            d1, d2 = self.derivative(k, t, 1), self.derivative(k, t, 2)
            speed = np.hypot(d1[:, 0], d1[:, 1])
            cross = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
            out.append(np.where(speed > 1e-12, cross / np.maximum(speed, 1e-12) ** 3, 0.0))
        if not self.closed:
            k = self.spans - 1
            d1, d2 = self.derivative(k, [1.0], 1), self.derivative(k, [1.0], 2)
            end_speed = float(np.hypot(*d1[0]))
            end_cross = float(d1[0, 0] * d2[0, 1] - d1[0, 1] * d2[0, 0])
            out.append(np.array([end_cross / end_speed**3 if end_speed > 1e-12 else 0.0]))
        res: FloatArray = np.concatenate(out)
        return res

    def nearest(
        self, xy: Sequence[float], per_span: int = SAMPLES_PER_SPAN
    ) -> tuple[int, float, float]:
        """The point of the curve nearest ``xy`` (m): its span, ``t`` and distance (m),
        refined by Newton steps from the nearest sample."""
        q = _vec(xy)
        pts, params = self.sample_params(per_span)
        i = int(np.argmin(np.hypot(*(pts - q).T)))
        k = min(int(params[i]), self.spans - 1)
        t = float(params[i] - k)
        for _ in range(8):
            d0 = self.evaluate(k, [t])[0] - q
            d1 = self.derivative(k, [t], 1)[0]
            d2 = self.derivative(k, [t], 2)[0]
            den = float(d1 @ d1 + d0 @ d2)
            if abs(den) < 1e-15:
                break
            t = min(max(t - float(d0 @ d1) / den, 0.0), 1.0)
        return k, t, float(np.linalg.norm(self.evaluate(k, [t])[0] - q))

    def anchor_stations(self, per_span: int = SAMPLES_PER_SPAN) -> FloatArray:
        """Arc length of each anchor from the first along the curve, m."""
        out = [0.0]
        for k in range(len(self.anchors) - 1):
            pts = self.evaluate(k, np.linspace(0.0, 1.0, per_span + 1))
            out.append(out[-1] + float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()))
        res: FloatArray = np.asarray(out)
        return res


# -- edits ------------------------------------------------------------------------------


def _with(path: BezierPath, anchors: Sequence[Anchor]) -> BezierPath:
    return BezierPath(tuple(anchors), path.closed)


def soft_anchor_weights(
    path: BezierPath, selected: Sequence[int], radius: float = 0.0, falloff: Falloff = "smooth"
) -> FloatArray:
    """Soft-selection weight of every anchor (1 for the selected), from its distance to
    the nearest selected anchor along the curve relative to ``radius`` (m; 0: only the
    selected move)."""
    n = len(path.anchors)
    sel = sorted({int(i) for i in selected})
    if not sel or sel[0] < 0 or sel[-1] >= n:
        raise IndexError(f"select anchors within 0..{n - 1}")
    w = np.zeros(n)
    w[sel] = 1.0
    if radius <= 0.0:
        return w
    s = path.anchor_stations()
    total = path.length() if path.closed else float(s[-1])
    d = np.abs(s[:, None] - s[sel][None, :])
    if path.closed:
        d = np.minimum(d, total - d)
    weight = falloff_weight(d.min(axis=1) / radius, falloff)
    out: FloatArray = np.maximum(w, weight)
    return out


def move_anchors(
    path: BezierPath,
    selected: Sequence[int],
    dx: float,
    dy: float,
    radius: float = 0.0,
    falloff: Falloff = "smooth",
) -> BezierPath:
    """Move the selected anchors by ``(dx, dy)`` (m), their handles with them, and their
    neighbours within ``radius`` (m, along the curve) partly (:func:`soft_anchor_weights`)."""
    w = soft_anchor_weights(path, selected, radius, falloff)
    return _with(
        path,
        [a.moved((wk * dx, wk * dy)) if wk else a for a, wk in zip(path.anchors, w, strict=True)],
    )


def set_anchor(path: BezierPath, index: int, point: Sequence[float]) -> BezierPath:
    """Put anchor ``index`` at ``point`` (m), its handles with it."""
    anchors = list(path.anchors)
    a = anchors[index]
    anchors[index] = replace(a, point=_tup(point))
    return _with(path, anchors)


def move_handle(
    path: BezierPath, index: int, side: Literal["in", "out"], handle: Sequence[float]
) -> BezierPath:
    """Set handle ``side`` of anchor ``index`` to ``handle`` (m, relative to the anchor).

    A smooth anchor's other handle turns to stay opposite (keeping its length; one of
    zero length stays zero), a symmetric anchor's also takes the same length, a corner's
    stays as it is.
    """
    anchors = list(path.anchors)
    a = anchors[index]
    h = _vec(handle)
    other = _vec(a.handle_out if side == "in" else a.handle_in)
    n = float(np.linalg.norm(h))
    if a.kind == "symmetric":
        other = -h
    elif a.kind == "smooth" and n > 1e-12 and float(np.linalg.norm(other)) > 1e-12:
        other = -h / n * float(np.linalg.norm(other))
    if side == "in":
        anchors[index] = replace(a, handle_in=_tup(h), handle_out=_tup(other))
    else:
        anchors[index] = replace(a, handle_out=_tup(h), handle_in=_tup(other))
    return _with(path, anchors)


def set_kind(path: BezierPath, index: int, kind: NodeKind) -> BezierPath:
    """Make anchor ``index`` smooth, symmetric or a corner. A smooth or symmetric anchor
    gets its handles lined up along their mean direction (a symmetric one also gets their
    mean length); a corner keeps them."""
    if kind not in NODE_KINDS:
        raise ValueError(f"unknown anchor kind {kind!r}")
    anchors = list(path.anchors)
    a = anchors[index]
    hin, hout = _vec(a.handle_in), _vec(a.handle_out)
    li, lo = float(np.linalg.norm(hin)), float(np.linalg.norm(hout))
    if kind != "corner" and li > 1e-12 and lo > 1e-12:
        d = hout / lo - hin / li
        nd = float(np.linalg.norm(d))
        if nd > 1e-12:
            d = d / nd
            if kind == "symmetric":
                li = lo = 0.5 * (li + lo)
            hin, hout = -d * li, d * lo
    anchors[index] = replace(a, handle_in=_tup(hin), handle_out=_tup(hout), kind=kind)
    return _with(path, anchors)


def split_span(path: BezierPath, k: int, t: float) -> BezierPath:
    """Insert an anchor on span ``k`` at parameter ``t`` in (0, 1) by de Casteljau's
    construction: the curve is unchanged (module docstring). The new anchor is smooth."""
    if not 0.0 < t < 1.0:
        raise ValueError("insert inside a span (0 < t < 1)")
    p = path.span(k)
    p01, p12, p23 = p[0] + t * (p[1] - p[0]), p[1] + t * (p[2] - p[1]), p[2] + t * (p[3] - p[2])
    p012, p123 = p01 + t * (p12 - p01), p12 + t * (p23 - p12)
    mid = p012 + t * (p123 - p012)
    n = len(path.anchors)
    anchors = list(path.anchors)
    a, b = anchors[k], anchors[(k + 1) % n]
    anchors[k] = replace(a, handle_out=_tup(p01 - p[0]))
    anchors[(k + 1) % n] = replace(b, handle_in=_tup(p23 - p[3]))
    new = Anchor(_tup(mid), _tup(p012 - mid), _tup(p123 - mid), "smooth")
    anchors.insert(k + 1, new)
    return _with(path, anchors)


def insert_at(path: BezierPath, xy: Sequence[float]) -> tuple[BezierPath, int]:
    """Insert an anchor where the curve passes nearest ``xy`` (m); returns the path and
    the new anchor's index (the curve is unchanged)."""
    k, t, _d = path.nearest(xy)
    t = min(max(t, 1e-3), 1.0 - 1e-3)
    return split_span(path, k, t), k + 1


def delete_anchor(path: BezierPath, index: int) -> BezierPath:
    """Remove anchor ``index``. Its two spans become one, whose handles are refitted to
    the curve they replace (keeping the end tangents, least squares, :mod:`.fit`); an end
    anchor of an open path is dropped with its span."""
    n = len(path.anchors)
    if n <= (3 if path.closed else 2):
        raise ValueError("a curve keeps at least its minimum number of anchors")
    anchors = list(path.anchors)
    if not path.closed and index in (0, n - 1):
        del anchors[index]
        if index == 0:
            anchors[0] = replace(anchors[0], handle_in=(0.0, 0.0))
        else:
            anchors[-1] = replace(anchors[-1], handle_out=(0.0, 0.0))
        return _with(path, anchors)
    from envelopelab.curves.fit import merge_spans

    before = (index - 1) % n
    a, b = anchors[before], anchors[(index + 1) % n]
    ctrl = merge_spans(path.span(before), path.span(index))
    anchors[before] = replace(a, handle_out=_tup(ctrl[1] - ctrl[0]))
    anchors[(index + 1) % n] = replace(b, handle_in=_tup(ctrl[2] - ctrl[3]))
    del anchors[index]
    return _with(path, anchors)


def straighten_span(path: BezierPath, k: int) -> BezierPath:
    """Make span ``k`` a straight line (its two handles zero)."""
    n = len(path.anchors)
    anchors = list(path.anchors)
    anchors[k] = replace(anchors[k], handle_out=(0.0, 0.0))
    anchors[(k + 1) % n] = replace(anchors[(k + 1) % n], handle_in=(0.0, 0.0))
    return _with(path, anchors)


def curve_span(path: BezierPath, k: int) -> BezierPath:
    """Give span ``k`` handles a third of its chord long, along the chords to the
    neighbouring anchors (a straight span becomes a gentle curve to drag)."""
    n = len(path.anchors)
    anchors = list(path.anchors)
    a, b = anchors[k], anchors[(k + 1) % n]
    pa, pb = _vec(a.point), _vec(b.point)
    chord = pb - pa
    third = float(np.linalg.norm(chord)) / 3.0
    if third <= 0.0:
        return path
    prev = _vec(anchors[(k - 1) % n].point) if (path.closed or k > 0) else pa - chord
    nxt = _vec(anchors[(k + 2) % n].point) if (path.closed or k + 2 < n) else pb + chord
    da, db = pb - prev, nxt - pa
    da = da / (float(np.linalg.norm(da)) or 1.0)
    db = db / (float(np.linalg.norm(db)) or 1.0)
    anchors[k] = replace(a, handle_out=_tup(da * third))
    anchors[(k + 1) % n] = replace(b, handle_in=_tup(-db * third))
    return _with(path, anchors)


def transform(
    path: BezierPath,
    matrix: npt.ArrayLike,
    pivot: Sequence[float] = (0.0, 0.0),
    selected: Sequence[int] | None = None,
    radius: float = 0.0,
    falloff: Falloff = "smooth",
) -> BezierPath:
    """Apply the 2 x 2 ``matrix`` about ``pivot`` (m) to the whole path, or to the
    ``selected`` anchors and their soft neighbours: points move to
    :math:`w\\,(M(p - c) + c) + (1 - w) p`, handles turn and stretch by :math:`M` times
    the same weight."""
    m = np.asarray(matrix, dtype=np.float64).reshape(2, 2)
    c = _vec(pivot)
    if selected is None:
        w = np.ones(len(path.anchors))
    else:
        w = soft_anchor_weights(path, selected, radius, falloff)
    out = []
    for a, wk in zip(path.anchors, w, strict=True):
        if not wk:
            out.append(a)
            continue
        p = _vec(a.point)
        q = m @ (p - c) + c
        hin, hout = _vec(a.handle_in), _vec(a.handle_out)
        out.append(
            replace(
                a,
                point=_tup(p + wk * (q - p)),
                handle_in=_tup(hin + wk * (m @ hin - hin)),
                handle_out=_tup(hout + wk * (m @ hout - hout)),
            )
        )
    return _with(path, out)


def scale_matrix(sx: float, sy: float) -> FloatArray:
    """Scaling by ``sx`` across and ``sy`` up (dimensionless)."""
    out: FloatArray = np.diag([float(sx), float(sy)])
    return out


def rotation_matrix(degrees: float) -> FloatArray:
    """Rotation anticlockwise by ``degrees``."""
    a = math.radians(degrees)
    out: FloatArray = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return out


def from_points(points: npt.ArrayLike, closed: bool = False) -> BezierPath:
    """A path of straight spans through ``points`` (m), every anchor a corner."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    return BezierPath(tuple(Anchor(_tup(p), kind="corner") for p in pts), closed)
