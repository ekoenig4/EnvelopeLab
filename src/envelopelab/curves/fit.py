r"""Fitting anchors and handles to a dense list of points.

:func:`fit_polyline` turns a polyline (a sampled profile, an imported outline) into a
Bézier path with few anchors whose curve stays within ``tolerance`` of every input point,
by Schneider's algorithm [Schneider]_:

1. the polyline is cut at its corners (turning by more than ``corner_angle`` at a point)
   and at the indices to keep; each run is fitted on its own and its ends are corner
   anchors;
2. a run is parametrised by chord length :math:`u_i`, and the cubic with given end
   tangents :math:`\hat t_1, \hat t_2` that best fits it in least squares,
   :math:`P_1 = P_0 + \alpha_1 \hat t_1`, :math:`P_2 = P_3 + \alpha_2 \hat t_2`, is
   solved for :math:`\alpha_1, \alpha_2` (:func:`fit_span`);
3. while the largest distance from a point to the curve at its parameter exceeds the
   tolerance, the parameters are improved by Newton steps on
   :math:`(B(u) - p)\cdot B'(u) = 0`, and if that is not enough the run is split at its
   worst point with a common tangent there (a smooth anchor) and both halves are fitted
   again.

The result passes through every corner and kept point exactly; elsewhere it deviates by
at most ``tolerance`` from the input points (checked at their parameters, so between
points of a coarse input it can stray further; inputs here are dense samples).

References
----------
.. [Schneider] P. J. Schneider, "An algorithm for automatically fitting digitized
   curves", in A. S. Glassner (ed.), *Graphics Gems*, Academic Press (1990), 612-626.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

from envelopelab.curves.bezier import Anchor, BezierPath, NodeKind

FloatArray = npt.NDArray[np.float64]

#: Default fit tolerance, m (source: assumed; the geometry tolerance of AGENTS.md, 1 mm).
DEFAULT_TOLERANCE = 1e-3
#: Newton refinements of the parameters before a run is split (source: assumed;
#: Schneider's iteration count order).
REFINE_STEPS = 12
#: A polyline turning by more than this at a point has a corner there, deg (source:
#: assumed; the samples of a smooth profile turn by well under a degree each).
CORNER_ANGLE = 35.0


def _unit(v: FloatArray) -> FloatArray:
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-15 else v


def _bezier(ctrl: FloatArray, u: FloatArray) -> FloatArray:
    t = u[:, None]
    s = 1.0 - t
    out: FloatArray = (
        s**3 * ctrl[0] + 3 * s**2 * t * ctrl[1] + 3 * s * t**2 * ctrl[2] + t**3 * ctrl[3]
    )
    return out


def _chord_params(pts: FloatArray) -> FloatArray:
    d = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    out: FloatArray = d / d[-1] if d[-1] > 0 else np.linspace(0.0, 1.0, len(pts))
    return out


def _generate(pts: FloatArray, u: FloatArray, t1: FloatArray, t2: FloatArray) -> FloatArray:
    """The least-squares cubic with end tangents ``t1``, ``t2`` (unit) at parameters
    ``u`` (Schneider's ``GenerateBezier``)."""
    p0, p3 = pts[0], pts[-1]
    b0, b1, b2, b3 = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u**2 * (1 - u), u**3
    a1, a2 = b1[:, None] * t1, b2[:, None] * t2
    c = np.array([[np.sum(a1 * a1), np.sum(a1 * a2)], [np.sum(a1 * a2), np.sum(a2 * a2)]])
    tmp = pts - (b0 + b1)[:, None] * p0 - (b2 + b3)[:, None] * p3
    x = np.array([np.sum(a1 * tmp), np.sum(a2 * tmp)])
    det = c[0, 0] * c[1, 1] - c[0, 1] * c[1, 0]
    seg = float(np.linalg.norm(p3 - p0))
    alpha = (
        np.linalg.solve(c, x)
        if abs(det) > 1e-14 * max(c[0, 0] * c[1, 1], 1e-30)
        else np.array([seg / 3, seg / 3])
    )
    eps = 1e-6 * seg
    if alpha[0] < eps or alpha[1] < eps:  # a degenerate fit: the heuristic handles
        alpha = np.array([seg / 3, seg / 3])
    out: FloatArray = np.vstack([p0, p0 + alpha[0] * t1, p3 + alpha[1] * t2, p3])
    return out


def _reparameterize(ctrl: FloatArray, pts: FloatArray, u: FloatArray) -> FloatArray:
    t = u[:, None]
    s = 1.0 - t
    q = _bezier(ctrl, u)
    d1 = 3 * (
        s**2 * (ctrl[1] - ctrl[0]) + 2 * s * t * (ctrl[2] - ctrl[1]) + t**2 * (ctrl[3] - ctrl[2])
    )
    d2 = 6 * (s * (ctrl[2] - 2 * ctrl[1] + ctrl[0]) + t * (ctrl[3] - 2 * ctrl[2] + ctrl[1]))
    num = np.sum((q - pts) * d1, axis=1)
    den = np.sum(d1 * d1, axis=1) + np.sum((q - pts) * d2, axis=1)
    step = np.where(np.abs(den) > 1e-15, num / np.where(den == 0, 1.0, den), 0.0)
    out: FloatArray = np.clip(u - step, 0.0, 1.0)
    out[0], out[-1] = 0.0, 1.0
    return out


def fit_span(
    points: npt.ArrayLike,
    left: npt.ArrayLike,
    right: npt.ArrayLike,
    params: npt.ArrayLike | None = None,
) -> FloatArray:
    """The single cubic (4 x 2 control points, m) from the first to the last of
    ``points`` (m) that best fits them in least squares, leaving along ``left`` and
    arriving against ``right`` (tangent directions; their lengths do not matter), from
    the parameters ``params`` of the points (default: by chord length)."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    t1 = _unit(np.asarray(left, dtype=np.float64).reshape(2))
    t2 = _unit(np.asarray(right, dtype=np.float64).reshape(2))
    u = _chord_params(pts) if params is None else np.asarray(params, dtype=np.float64)
    ctrl = _generate(pts, u, t1, t2)
    for _ in range(10):
        u = _reparameterize(ctrl, pts, u)
        ctrl = _generate(pts, u, t1, t2)
    return ctrl


Span = tuple[int, int, FloatArray]  # first and last index into the run, control points


def _fit_one(
    pts: FloatArray, t1: FloatArray, t2: FloatArray, tol: float
) -> tuple[FloatArray, float]:
    """The least-squares cubic with end tangents ``t1``, ``t2`` and its largest error,
    the parameters refined by Newton steps until it is within ``tol`` or
    :data:`REFINE_STEPS` are spent (the chord-length guess overstates the error)."""
    if len(pts) == 2:
        d = float(np.linalg.norm(pts[1] - pts[0])) / 3.0
        return np.vstack([pts[0], pts[0] + d * t1, pts[1] + d * t2, pts[1]]), 0.0
    u = _chord_params(pts)
    ctrl = _generate(pts, u, t1, t2)
    err = float(np.linalg.norm(_bezier(ctrl, u) - pts, axis=1).max())
    for _ in range(REFINE_STEPS):
        if err <= tol:
            break
        u = _reparameterize(ctrl, pts, u)
        ctrl = _generate(pts, u, t1, t2)
        err = float(np.linalg.norm(_bezier(ctrl, u) - pts, axis=1).max())
    return ctrl, err


def _split_tangent(pts: FloatArray, k: int) -> FloatArray:
    """The direction back along the run at point ``k``: the slope of the parabola through
    it and its two neighbours."""
    a, b, c = pts[k - 1], pts[k], pts[k + 1]
    la, lc = float(np.linalg.norm(b - a)), float(np.linalg.norm(c - b))
    centre = _unit((a - b) * lc / max(la, 1e-15) - (c - b) * la / max(lc, 1e-15))
    return centre if float(np.linalg.norm(centre)) > 1e-15 else _unit(a - b)


def _fit_run(
    pts: FloatArray, t1: FloatArray, t2: FloatArray, tol: float, offset: int = 0
) -> list[Span]:
    """Spans fitting ``pts`` within ``tol``: one cubic, or the run halved by length with
    a common tangent at the cut and both halves fitted again."""
    ctrl, err = _fit_one(pts, t1, t2, tol)
    if err <= tol or len(pts) <= 3:
        return [(offset, offset + len(pts) - 1, ctrl)]
    # Halve by length (balanced spans; the merge pass then removes needless cuts).
    split = min(max(int(np.searchsorted(_chord_params(pts), 0.5)), 1), len(pts) - 2)
    centre = _split_tangent(pts, split)
    return _fit_run(pts[: split + 1], t1, centre, tol, offset) + _fit_run(
        pts[split:], -centre, t2, tol, offset + split
    )


def _merge(run: FloatArray, spans: list[Span], tol: float) -> list[Span]:
    """Remove every anchor between two spans whose points one cubic (with the outer
    tangents) fits within ``tol``, the cheapest first, until none can go."""
    spans = list(spans)
    while len(spans) > 1:
        best: tuple[float, int, FloatArray] | None = None
        for k in range(len(spans) - 1):
            (a, _m, c1), (_m2, b, c2) = spans[k], spans[k + 1]
            t1, t2 = _unit(c1[1] - c1[0]), _unit(c2[2] - c2[3])
            if float(np.linalg.norm(t1)) < 1e-15 or float(np.linalg.norm(t2)) < 1e-15:
                continue
            ctrl, err = _fit_one(run[a : b + 1], t1, t2, tol)
            if err <= tol and (best is None or err < best[0]):
                best = (err, k, ctrl)
        if best is None:
            break
        _e, k, ctrl = best
        spans[k : k + 2] = [(spans[k][0], spans[k + 1][1], ctrl)]
    return spans


def _end_tangent(pts: FloatArray, at_start: bool) -> FloatArray:
    """Direction of a run at its start (along it) or end (back along it): the slope at
    the end of a parabola fitted by least squares to its first or last few points (a
    chord over them is off by about one sampling angle)."""
    run = pts if at_start else pts[::-1]
    m = min(7, len(run))
    if m < 3:
        return _unit(run[1] - run[0])
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(run[:m], axis=0), axis=1))])
    if s[-1] <= 0.0:
        return _unit(run[1] - run[0])
    s = s / s[-1]
    d = np.array([np.polyfit(s, run[:m, c], 2)[1] for c in range(2)])  # slope at s = 0
    return _unit(d) if float(np.linalg.norm(d)) > 1e-15 else _unit(run[1] - run[0])


def corners(points: npt.ArrayLike, angle: float = CORNER_ANGLE, closed: bool = False) -> list[int]:
    """Indices where the polyline turns by more than ``angle`` (deg)."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    n = len(pts)
    out = []
    idx = range(n) if closed else range(1, n - 1)
    for i in idx:
        a, b = pts[i] - pts[(i - 1) % n], pts[(i + 1) % n] - pts[i]
        na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        if na < 1e-15 or nb < 1e-15:
            continue
        cos = float(np.clip(a @ b / (na * nb), -1.0, 1.0))
        if math.degrees(math.acos(cos)) > angle:
            out.append(i)
    return out


def _dedupe(pts: FloatArray) -> FloatArray:
    keep = np.concatenate([[True], np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-12])
    out: FloatArray = pts[keep]
    return out


def fit_polyline(
    points: npt.ArrayLike,
    tolerance: float = DEFAULT_TOLERANCE,
    closed: bool = False,
    corner_angle: float = CORNER_ANGLE,
    keep: Sequence[int] = (),
) -> BezierPath:
    """Anchors and handles whose curve stays within ``tolerance`` (m) of ``points`` (m)
    (module docstring). Corners (turning by more than ``corner_angle``, deg) and the
    indices in ``keep`` become corner anchors exactly on their points; every other anchor
    is smooth.

    Raises
    ------
    ValueError
        For fewer than two distinct points or a tolerance that is not positive.
    """
    if not tolerance > 0.0:
        raise ValueError("the fit tolerance must be positive")
    raw = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if closed and len(raw) > 1 and np.allclose(raw[0], raw[-1]):
        raw = raw[:-1]
    pts = _dedupe(raw)
    if len(pts) < 2:
        raise ValueError("fit at least two distinct points")
    n = len(pts)
    cuts = sorted(
        set(corners(pts, corner_angle, closed)) | {int(k) % n for k in keep if 0 <= k < n}
    )
    if closed:
        if not cuts:
            cuts = [0]
        start = cuts[0]
        ring = np.vstack([pts[start:], pts[:start], pts[start : start + 1]])
        cuts = [(c - start) % n for c in cuts] + [n]
        work = ring
    else:
        cuts = sorted({0, n - 1, *cuts})
        work = pts
    ctrls: list[FloatArray] = []
    kinds: list[NodeKind] = []
    for a, b in zip(cuts[:-1], cuts[1:], strict=True):
        run = work[a : b + 1]
        if closed and len(cuts) == 2:
            # A smooth closed curve: one tangent at the seam for both ends.
            seam = _unit(work[1] - work[-2])
            t1, t2 = seam, -seam
            first_kind: NodeKind = "smooth"
        else:
            t1, t2 = _end_tangent(run, True), _end_tangent(run, False)
            first_kind = "corner"
        spans = [c for _a, _b, c in _merge(run, _fit_run(run, t1, t2, tolerance), tolerance)]
        kinds += [first_kind] + ["smooth"] * (len(spans) - 1)
        ctrls += spans
    anchors: list[Anchor] = []
    for i, ctrl in enumerate(ctrls):
        prev = ctrls[i - 1] if (i > 0 or closed) else None
        hin = (0.0, 0.0) if prev is None else tuple(float(v) for v in prev[2] - prev[3])
        anchors.append(
            Anchor(
                (float(ctrl[0, 0]), float(ctrl[0, 1])),
                hin,  # type: ignore[arg-type]
                (float(ctrl[1, 0] - ctrl[0, 0]), float(ctrl[1, 1] - ctrl[0, 1])),
                kinds[i],
            )
        )
    if not closed:
        last = ctrls[-1]
        anchors.append(
            Anchor(
                (float(last[3, 0]), float(last[3, 1])),
                (float(last[2, 0] - last[3, 0]), float(last[2, 1] - last[3, 1])),
                (0.0, 0.0),
                "corner",
            )
        )
    return BezierPath(tuple(anchors), closed)


def deviation(path: BezierPath, points: npt.ArrayLike) -> float:
    """Largest distance from ``points`` (m) to the curve of ``path`` (m), measured to its
    densely sampled polyline."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    line = path.sample(256)
    if path.closed:
        line = np.vstack([line, line[:1]])
    a, b = line[:-1], line[1:]
    ab = b - a
    worst = 0.0
    for p in pts:
        t = np.clip(np.sum((p - a) * ab, axis=1) / np.maximum(np.sum(ab * ab, axis=1), 1e-30), 0, 1)
        d = np.min(np.hypot(*(a + t[:, None] * ab - p).T))
        worst = max(worst, float(d))
    return worst


def merge_spans(first: npt.ArrayLike, second: npt.ArrayLike, samples: int = 64) -> FloatArray:
    r"""One cubic (4 x 2, m) replacing two consecutive spans (each 4 x 2, m; the end of
    ``first`` is the start of ``second``), keeping the outer end points and tangents.

    If the two came from one cubic split at :math:`t_0` (de Casteljau), that cubic's
    handles are the outer handles divided by :math:`t_0` and :math:`1 - t_0`, and a point
    at :math:`t` of the first span lies at :math:`t_0 t` on it (of the second at
    :math:`t_0 + (1 - t_0) t`). :math:`t_0` is found by golden-section search on the
    squared misfit of the two spans' samples, and the least-squares fit
    (:func:`fit_span`) then starts from those parameters: a split span is recovered
    exactly and any other pair fitted closely.
    """
    a = np.asarray(first, dtype=np.float64).reshape(4, 2)
    b = np.asarray(second, dtype=np.float64).reshape(4, 2)
    t = np.linspace(0.0, 1.0, samples + 1)
    pts = np.vstack([_bezier(a, t)[:-1], _bezier(b, t)])

    def candidate(t0: float) -> tuple[FloatArray, FloatArray]:
        ctrl = np.vstack([a[0], a[0] + (a[1] - a[0]) / t0, b[3] + (b[2] - b[3]) / (1.0 - t0), b[3]])
        u = np.concatenate([t0 * t[:-1], t0 + (1.0 - t0) * t])
        return ctrl, u

    def misfit(t0: float) -> float:
        ctrl, u = candidate(t0)
        return float(np.sum((_bezier(ctrl, u) - pts) ** 2))

    lo, hi = 1e-3, 1.0 - 1e-3
    g = (math.sqrt(5.0) - 1.0) / 2.0
    x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
    f1, f2 = misfit(x1), misfit(x2)
    for _ in range(60):
        if f1 < f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - g * (hi - lo)
            f1 = misfit(x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + g * (hi - lo)
            f2 = misfit(x2)
    t0 = 0.5 * (lo + hi)
    ctrl, u = candidate(t0)
    left, right = a[1] - a[0], b[2] - b[3]
    if float(np.linalg.norm(left)) < 1e-15 or float(np.linalg.norm(right)) < 1e-15:
        return ctrl
    fitted = fit_span(pts, left, right, u)

    # Keep the better of the two (the least squares can only improve a split span).
    def err(c: FloatArray) -> float:
        return float(np.sum((_bezier(c, u) - pts) ** 2))

    return fitted if err(fitted) <= err(ctrl) else ctrl
