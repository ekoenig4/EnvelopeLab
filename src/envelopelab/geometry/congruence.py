r"""Congruence of flat pattern outlines: is one piece another piece moved, turned or
turned over?

Two pieces can be cut from one paper template when one outline is the other moved in
the plane, turned and possibly turned over (mirrored) - a rigid motion
:math:`\mathbf{x} \mapsto R\,S\,\mathbf{x} + \mathbf{t}` with :math:`R` a rotation and
:math:`S` either the identity or the reflection :math:`\operatorname{diag}(-1, 1)` - to
within a tolerance :math:`\varepsilon`. The measure is the symmetric Hausdorff distance
between the outlines (closed polylines),

.. math::

    d_H(A, B) = \max\Big(\sup_{a \in A} \inf_{b \in B} \lVert a - b \rVert,\;
                         \sup_{b \in B} \inf_{a \in A} \lVert a - b \rVert\Big),

so every point of either outline lies within :math:`\varepsilon` of the other: the piece
cut from the shared template differs from its own outline by at most :math:`\varepsilon`
anywhere.

The motion is found in three steps:

1. **Quick rejection** by invariants that a Hausdorff distance :math:`\le \varepsilon`
   bounds: the diameters differ by at most :math:`2\varepsilon` and the areas by at most
   :math:`\varepsilon (P_A + P_B) + \pi \varepsilon^2` (the symmetric difference lies in
   the :math:`\varepsilon`-bands of the boundaries).
2. **Coarse alignment**: both outlines resampled at :math:`N` points equally spaced in
   arc length; for every cyclic shift (and, for the mirror, the reflected outline taken
   in reverse order so that it keeps its orientation) the best rotation is the
   orthogonal Procrustes (Kabsch) solution, and the shifts with the smallest RMS
   distance are kept.
3. **Refinement** by point-to-line iterative closest points: each resampled point is
   paired with its nearest point on the other outline (its nearest sample, the outline
   sampled every :math:`\varepsilon/2`) and the motion that minimises the squared
   distances *across* the outline there (along its normal; linearised in the small turn)
   is solved again until it settles. Unlike point-to-point pairing it lets the outlines
   slide along each other freely, so the error of the coarse pairing (up to half a
   sample spacing along the outline) is removed in a few iterations. A
   candidate whose resampled points lie farther than :math:`\varepsilon` from the other
   outline is rejected at once (a lower bound of the Hausdorff distance).

The verdict is then measured, not estimated: both moved outlines are sampled at most
:math:`h = \varepsilon/4` apart and the largest distance from a sample of either to the
nearest sample of the other, plus :math:`h/2`, bounds the Hausdorff distance from above
(every point lies within :math:`h/2` of a sample, and the distance to the nearest sample
is at least the distance to the outline). The match is accepted only when this bound is
within :math:`\varepsilon`.

Assumptions and valid range: outlines are simple closed polylines in m without the
first vertex repeated; the rigid motion is planar (pattern pieces lie flat). Pieces
symmetric under a turn give several equally good motions; any one is returned.

References
----------
.. [Kabsch] W. Kabsch, "A solution for the best rotation to relate two sets of vectors",
   *Acta Cryst.* A32, 922-923 (1976).
.. [BeslMcKay] P. J. Besl and N. D. McKay, "A method for registration of 3-D shapes",
   *IEEE Trans. PAMI* 14(2), 239-256 (1992): iterative closest points.
.. [ChenMedioni] Y. Chen and G. Medioni, "Object modelling by registration of multiple
   range images", *Image Vision Comput.* 10(3), 145-155 (1992): point-to-plane
   (here point-to-line) iterative closest points.
.. [Alt] H. Alt and L. J. Guibas, "Discrete geometric shapes: matching, interpolation,
   and approximation", in *Handbook of Computational Geometry*, Elsevier (2000):
   Hausdorff distance of polygonal curves.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

#: Default tolerance of a shared template, m (the project's geometry tolerance, 1 mm).
DEFAULT_TOLERANCE = 1e-3
#: Points per outline for the coarse alignment.
COARSE_SAMPLES = 128
#: Most iterations of the closest-point refinement (it stops when the motion settles).
REFINE_ITERATIONS = 30
_MIRROR = np.diag([-1.0, 1.0])


@dataclass(frozen=True)
class OutlineMatch:
    """A rigid motion that carries one outline onto another.

    Attributes
    ----------
    rotation : ndarray, shape (2, 2)
        Proper rotation :math:`R` (determinant +1).
    translation : ndarray, shape (2,)
        Translation :math:`\\mathbf{t}`, m.
    mirrored : bool
        The outline is turned over first (:math:`S = \\operatorname{diag}(-1, 1)`): the
        piece is cut with the template turned over.
    deviation : float
        Measured Hausdorff distance of the moved outline from the target (plus the
        sampling bound), m.
    """

    rotation: FloatArray
    translation: FloatArray
    mirrored: bool
    deviation: float

    def apply(self, points: npt.ArrayLike) -> FloatArray:
        """``points`` (m, shape ``(n, 2)``) of the matched outline's frame, in the target's
        frame: :math:`R S \\mathbf{x} + \\mathbf{t}`, m."""
        pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
        if self.mirrored:
            pts = pts @ _MIRROR
        out: FloatArray = pts @ self.rotation.T + self.translation
        return out


def _closed(points: FloatArray) -> FloatArray:
    return np.vstack([points, points[:1]])


def perimeter(outline: npt.ArrayLike) -> float:
    """Length of a closed outline, m."""
    pts = np.asarray(outline, dtype=np.float64)
    return float(np.linalg.norm(np.diff(_closed(pts), axis=0), axis=1).sum())


def _area(points: FloatArray) -> float:
    x, y = points[:, 0], points[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _diameter(points: FloatArray) -> float:
    from scipy.spatial import ConvexHull, QhullError

    try:
        hull = points[ConvexHull(points).vertices]
    except (QhullError, ValueError):  # degenerate (collinear) outline
        hull = points
    d = hull[:, None, :] - hull[None, :, :]
    return float(np.sqrt((d**2).sum(axis=2).max()))


def resample_closed(outline: npt.ArrayLike, count: int) -> FloatArray:
    """``count`` points equally spaced in arc length round a closed outline (m), from its
    first vertex."""
    pts = _closed(np.asarray(outline, dtype=np.float64))
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    t = np.linspace(0.0, s[-1], count, endpoint=False)
    return np.column_stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])])


def _kabsch(source: FloatArray, target: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Rotation and translation minimising the squared distances of paired points."""
    cs, ct = source.mean(axis=0), target.mean(axis=0)
    h = (source - cs).T @ (target - ct)
    u, _s, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(vt.T @ u.T)) or 1.0
    r = vt.T @ np.diag([1.0, d]) @ u.T
    return r, ct - cs @ r.T


def closest_on_outline(points: FloatArray, outline: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Nearest point of a closed ``outline`` to each of ``points`` and its distance, m."""
    a = outline
    b = np.roll(outline, -1, axis=0)
    ab = b - a
    length2 = np.maximum((ab**2).sum(axis=1), 1e-30)
    best_d = np.full(len(points), np.inf)
    best_p = np.zeros_like(points)
    # Chunks keep the (points x segments) arrays small for long outlines.
    for start in range(0, len(points), 2048):
        p = points[start : start + 2048]
        t = np.clip(((p[:, None, :] - a[None]) * ab[None]).sum(axis=2) / length2, 0.0, 1.0)
        q = a[None] + t[..., None] * ab[None]
        d = np.linalg.norm(q - p[:, None, :], axis=2)
        k = d.argmin(axis=1)
        rows = np.arange(len(p))
        best_d[start : start + 2048] = d[rows, k]
        best_p[start : start + 2048] = q[rows, k]
    return best_p, best_d


def hausdorff(a: npt.ArrayLike, b: npt.ArrayLike, spacing: float) -> float:
    """An upper bound of the symmetric Hausdorff distance of two closed outlines, m.

    Both outlines are sampled at most ``spacing`` apart. Every point of an outline lies
    within ``spacing / 2`` of one of its samples, and a sample's distance to the nearest
    sample of the other outline is at least its distance to that outline, so the largest
    nearest-sample distance plus ``spacing / 2`` bounds the Hausdorff distance from above
    (it exceeds it by at most ``spacing``).
    """
    from scipy.spatial import cKDTree

    pa = np.asarray(a, dtype=np.float64)
    pb = np.asarray(b, dtype=np.float64)
    sa = resample_closed(pa, max(int(math.ceil(perimeter(pa) / spacing)), len(pa)))
    sb = resample_closed(pb, max(int(math.ceil(perimeter(pb) / spacing)), len(pb)))
    da, _ia = cKDTree(sb).query(sa)
    db, _ib = cKDTree(sa).query(sb)
    return max(float(np.max(da)), float(np.max(db))) + 0.5 * spacing


def _candidates(a: FloatArray, b: FloatArray) -> list[tuple[float, FloatArray]]:
    """Every cyclic pairing of resampled ``b`` with ``a``, smallest RMS (after the best
    rotation) first: (rms, b's samples in a's order)."""
    out: list[tuple[float, FloatArray]] = []
    for k in range(len(b)):
        bk = np.roll(b, -k, axis=0)
        r, t = _kabsch(bk, a)
        rms = float(np.sqrt(((bk @ r.T + t - a) ** 2).sum(axis=1).mean()))
        out.append((rms, bk))
    out.sort(key=lambda c: c[0])
    return out


def _refine(
    paired: FloatArray,
    r: FloatArray,
    t: FloatArray,
    tree: Any,
    dense: FloatArray,
    normals: FloatArray,
) -> tuple[FloatArray, FloatArray]:
    """Point-to-line iterative closest points: the motion of ``paired`` that minimises
    the squared distances across the target outline (along its normals) at the nearest
    samples, linearised in the small turn and solved again until it settles."""
    for _ in range(REFINE_ITERATIONS):
        moved = paired @ r.T + t
        _d, idx = tree.query(moved)
        q, n = dense[idx], normals[idx]
        centre = moved.mean(axis=0)
        rel = moved - centre
        perp = np.column_stack([-rel[:, 1], rel[:, 0]])
        a = np.column_stack([(perp * n).sum(axis=1), n[:, 0], n[:, 1]])
        b = -((moved - q) * n).sum(axis=1)
        x, *_rest = np.linalg.lstsq(a, b, rcond=None)
        c, s = math.cos(float(x[0])), math.sin(float(x[0]))
        turn = np.array([[c, -s], [s, c]])
        r = turn @ r
        t = (t - centre) @ turn.T + centre + x[1:3]
        if abs(float(x[0])) < 1e-9 and float(np.hypot(x[1], x[2])) < 1e-9:
            break
    return r, t


def match_outline(
    target: npt.ArrayLike,
    outline: npt.ArrayLike,
    tolerance: float = DEFAULT_TOLERANCE,
    allow_mirror: bool = True,
    score: Callable[[OutlineMatch], float] | None = None,
) -> OutlineMatch | None:
    """The rigid motion carrying ``outline`` onto ``target`` within ``tolerance``, if any.

    Parameters
    ----------
    target, outline : array_like, shape (n, 2)
        Closed outlines (first vertex not repeated), m.
    tolerance : float
        Largest Hausdorff distance accepted, m (default 1 mm).
    allow_mirror : bool
        Try ``outline`` turned over as well.
    score : callable, optional
        Chooses among motions that all fit the outlines (a piece symmetric under a turn
        or turning over, such as a round disc): the motion with the smallest score is
        returned, e.g. the distance between the pieces' marks once moved (m). Without
        it, the first motion found.

    Returns
    -------
    OutlineMatch or None
        The motion (preferring one without turning over), or None when the outlines are
        not congruent within ``tolerance``.
    """
    if tolerance <= 0.0:
        raise ValueError("tolerance must be positive")
    a = np.asarray(target, dtype=np.float64)
    b = np.asarray(outline, dtype=np.float64)
    pa, pb = perimeter(a), perimeter(b)
    if abs(_diameter(a) - _diameter(b)) > 2.0 * tolerance:
        return None
    if abs(_area(a) - _area(b)) > tolerance * (pa + pb) + math.pi * tolerance**2:
        return None
    from scipy.spatial import cKDTree

    sa = resample_closed(a, COARSE_SAMPLES)
    sb = resample_closed(b, COARSE_SAMPLES)
    spacing = tolerance / 4.0
    # Closest points for the refinement from the target sampled every half tolerance: a
    # nearest sample is at most half that spacing farther than the outline itself.
    fine = tolerance / 2.0
    dense = resample_closed(a, max(int(math.ceil(pa / fine)), len(a)))
    tree = cKDTree(dense)
    tangent = np.roll(dense, -1, axis=0) - np.roll(dense, 1, axis=0)
    normals = np.column_stack([tangent[:, 1], -tangent[:, 0]])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    found: list[tuple[float, bool, float, OutlineMatch]] = []
    for mirrored in (False, True) if allow_mirror else (False,):
        source = sb @ _MIRROR if mirrored else sb
        if mirrored:
            source = source[::-1]  # keep the outline's direction round the piece
        pairings = _candidates(sa, source)
        if score is None:
            pairings = pairings[:3]
        else:  # every pairing about as good as the best (all of them for a disc)
            pairings = [c for c in pairings if c[0] <= pairings[0][0] + tolerance]
        for rms, paired in pairings:
            r, t = _kabsch(paired, sa)
            r, t = _refine(paired, r, t, tree, dense, normals)
            match = OutlineMatch(r, t, mirrored, 0.0)
            # The coarse samples' distances are a lower bound of the Hausdorff distance
            # (less the sampling slack): most non-matches end here, before the dense
            # measurement.
            near, _i = tree.query(paired @ r.T + t)
            if float(np.max(near)) - 0.5 * fine > tolerance:
                continue
            if closest_on_outline(sa, match.apply(b))[1].max() > tolerance:
                continue
            if score is None:
                deviation = hausdorff(a, match.apply(b), spacing)
                if deviation <= tolerance:
                    return OutlineMatch(r, t, mirrored, deviation)
                continue
            found.append((score(match), mirrored, rms, match))
    # Scores within the tolerance are as good as each other: then the template is not
    # turned over if it need not be.
    best = min((f[0] for f in found), default=0.0)
    found.sort(key=lambda f: (f[0] > best + tolerance, f[1], f[0], f[2]))
    for _score, _mirrored, _rms, match in found:
        deviation = hausdorff(a, match.apply(b), spacing)
        if deviation <= tolerance:
            return OutlineMatch(match.rotation, match.translation, match.mirrored, deviation)
    return None


def resample_open(points: FloatArray, spacing: float) -> FloatArray:
    """An open polyline (m) resampled at most ``spacing`` apart, both ends kept."""
    pts = np.asarray(points, dtype=np.float64)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    n = max(int(math.ceil(s[-1] / spacing)) + 1, 2)
    t = np.linspace(0.0, s[-1], n)
    return np.column_stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])])


def fit_edges(
    target: Sequence[npt.ArrayLike],
    source: Sequence[npt.ArrayLike],
    mirrored: bool = False,
    tolerance: float = DEFAULT_TOLERANCE,
    start: tuple[npt.ArrayLike, npt.ArrayLike] | None = None,
) -> OutlineMatch:
    r"""The rigid motion that lays the edges ``source`` along the edges ``target``.

    Unlike :func:`match_outline` the outlines need not be the same: each source edge
    need only lie along its target edge, and may be shorter (a gore whose rim is higher
    up lies along part of a deeper gore's sides). The fit starts from ``start``, points of
    the target and of the source (as it is, before turning over) that correspond one to
    one, or else from the first edges of the two lists (equal length, in the given order
    once turned over); the motion is then refined by point-to-line closest points over
    every edge.

    Parameters
    ----------
    target, source : sequence of array_like, shape (n, 2)
        Corresponding open polylines (edges), m. With ``mirrored`` the source edges are
        those of the piece turned over (each turned-over edge lies along the target edge
        in the same position of the list), in their own directions.
    mirrored : bool
        Turn the source over first (:math:`S = \operatorname{diag}(-1, 1)`).
    tolerance : float
        Sampling of the edges (a quarter of it), m.
    start : (array_like, array_like), optional
        Corresponding points (m, the same number) of the target and the source.

    Returns
    -------
    OutlineMatch
        The motion; ``deviation`` is an upper bound of the largest distance of a moved
        source edge from its target edge, m (every point within half the sampling of a
        sample, each sample's distance to the nearest target sample at least its distance
        to the target edge).
    """
    from scipy.spatial import cKDTree

    spacing = tolerance / 4.0
    flip = _MIRROR if mirrored else np.eye(2)
    src = [np.asarray(e, dtype=np.float64) @ flip for e in source]
    tgt = [np.asarray(e, dtype=np.float64) for e in target]
    if start is not None:
        a = np.asarray(start[0], dtype=np.float64)
        b = np.asarray(start[1], dtype=np.float64) @ flip
    else:
        a = resample_open(tgt[0], max(_length(tgt[0]) / 63.0, 1e-9))
        b = resample_open(src[0], max(_length(src[0]) / 63.0, 1e-9))
    n = min(len(a), len(b))
    r, t = _kabsch(b[:n], a[:n])
    dense_parts, normal_parts = [], []
    for edge in tgt:
        d = resample_open(edge, spacing)
        tangent = np.gradient(d, axis=0)
        normal = np.column_stack([tangent[:, 1], -tangent[:, 0]])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
        dense_parts.append(d)
        normal_parts.append(normal)
    dense = np.vstack(dense_parts)
    normals = np.vstack(normal_parts)
    tree = cKDTree(dense)
    samples = np.vstack([resample_open(e, max(_length(e) / 64.0, spacing)) for e in src])
    r, t = _refine(samples, r, t, tree, dense, normals)
    # The deviation is measured edge by edge (an edge against its own target edge).
    worst = 0.0
    for edge_s, edge_t in zip(src, dense_parts, strict=True):
        moved = resample_open(edge_s, spacing) @ r.T + t
        near, _i = cKDTree(edge_t).query(moved)
        worst = max(worst, float(np.max(near)))
    # A turned-over source is reported as the motion of the piece as it is (S first).
    return OutlineMatch(r, t, mirrored, worst + 0.5 * spacing)


def _length(points: npt.ArrayLike) -> float:
    pts = np.asarray(points, dtype=np.float64)
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())


def _inside_or_near(points: FloatArray, outline: FloatArray, tolerance: float) -> bool:
    """Every point inside the closed ``outline`` or within ``tolerance`` of it (m)."""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    a, b = outline, np.roll(outline, -1, axis=0)
    crosses = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    inside = (np.sum(crosses & (x < at), axis=1) % 2) == 1
    if bool(np.all(inside)):
        return True
    _q, d = closest_on_outline(points[~inside], outline)
    return bool(np.all(d <= tolerance))


#: Nudges (m) tried when a union meets a degenerate case (edges almost on each other).
_UNION_NUDGES = (0.0, 1e-7, -3e-7, 1e-6, -3e-6, 1e-5)


def polygon_union(a: npt.ArrayLike, b: npt.ArrayLike, tolerance: float = 1e-5) -> FloatArray | None:
    """The outline of the union of two overlapping closed outlines (m), or None.

    The union is clipped by the Greiner-Hormann algorithm (``ezdxf.math.clipping``,
    G. Greiner and K. Hormann, "Efficient clipping of arbitrary polygons", *ACM Trans.
    Graph.* 17(2), 71-83, 1998), which can go wrong where edges almost lie on each other
    (two gores' common sides). The result is therefore checked: it must contain both
    outlines (within ``tolerance``) and its area must lie between the larger of theirs
    and their sum; if not, the outlines are clipped the other way round and ``b`` nudged
    by up to 0.01 mm and clipped again. None when no try passes (or the outlines do not
    overlap).
    """
    from ezdxf.math import Vec2
    from ezdxf.math.clipping import greiner_hormann_union

    pa = np.asarray(a, dtype=np.float64)
    pb = np.asarray(b, dtype=np.float64)
    low, high = max(_area(pa), _area(pb)), _area(pa) + _area(pb)
    tries = [(nudge, swap) for nudge in _UNION_NUDGES for swap in (False, True)]
    for nudge, swap in tries:
        shifted = pb + np.array([nudge, -0.7 * nudge])
        first, second = (shifted, pa) if swap else (pa, shifted)
        try:
            result = greiner_hormann_union([Vec2(*p) for p in first], [Vec2(*p) for p in second])
        except (ValueError, ZeroDivisionError, IndexError):
            continue
        if len(result) != 1:
            continue
        out = np.array([(v.x, v.y) for v in result[0]], dtype=np.float64)
        if len(out) > 1 and np.allclose(out[0], out[-1]):
            out = out[:-1]
        area = _area(out)
        if not low * (1.0 - 1e-9) <= area <= high * (1.0 + 1e-9):
            continue
        if _inside_or_near(pa, out, tolerance + abs(nudge)) and _inside_or_near(
            pb, out, tolerance + abs(nudge)
        ):
            return out
    return None


def group_congruent(
    outlines: Sequence[npt.ArrayLike],
    tolerance: float = DEFAULT_TOLERANCE,
    allow_mirror: bool = True,
) -> list[list[tuple[int, OutlineMatch | None]]]:
    """Outlines grouped by congruence, in order: each group's first outline is its
    representative, the others carry the motion onto it.

    Parameters
    ----------
    outlines : sequence of array_like
        Closed outlines, m.
    tolerance : float
        Largest Hausdorff distance from the representative, m.
    allow_mirror : bool
        Outlines turned over may share a group.

    Returns
    -------
    list of list of (int, OutlineMatch or None)
        Groups in the order of their first outline; each entry is an outline's index and
        its motion onto the representative (None for the representative itself).
    """
    groups: list[list[tuple[int, OutlineMatch | None]]] = []
    for i, outline in enumerate(outlines):
        for group in groups:
            match = match_outline(outlines[group[0][0]], outline, tolerance, allow_mirror)
            if match is not None:
                group.append((i, match))
                break
        else:
            groups.append([(i, None)])
    return groups
