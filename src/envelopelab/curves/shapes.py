r"""Basic shapes as Bézier pieces: circular and elliptical arcs, and straight runs.

A circular arc of radius :math:`R` turning by :math:`\theta \le 90°` is one cubic span
whose handles are tangent to the circle and

.. math:: k = \tfrac43 \tan(\theta / 4)\, R

long [Riskus]_; its largest radial error is :math:`2.7 \times 10^{-4} R` at
:math:`\theta = 90°` and falls as :math:`\theta^6`. A longer arc is split into equal
spans of at most 90°. An elliptical arc is a circular arc scaled along the axes (an affine
map takes a Bézier curve to the Bézier curve of the mapped control points, so it is
exact for the approximation). These pieces are anchors to join into paths
(:mod:`envelopelab.curves.bezier`).

References
----------
.. [Riskus] A. Riškus, "Approximation of a cubic Bézier curve by circular arcs and vice
   versa", *Information Technology and Control* 35(4), 371-378 (2006).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from envelopelab.curves.bezier import Anchor, NodeKind, Point


def arc(
    centre: Sequence[float],
    radius_x: float,
    start_deg: float,
    end_deg: float,
    radius_y: float | None = None,
    first: NodeKind = "corner",
    last: NodeKind = "corner",
) -> list[Anchor]:
    """Anchors of the arc of the ellipse with semi-axes ``radius_x``, ``radius_y`` (m;
    default a circle) about ``centre`` (m), from ``start_deg`` to ``end_deg`` (deg,
    anticlockwise from +x; the arc runs the way from the first to the second, either way
    round). Interior anchors are smooth; the ends take ``first`` and ``last``, with only
    their handle along the arc set.

    Raises
    ------
    ValueError
        For a radius that is not positive or an arc of no turn.
    """
    ry = radius_x if radius_y is None else radius_y
    if not (radius_x > 0.0 and ry > 0.0):
        raise ValueError("an arc needs positive radii")
    turn = float(end_deg) - float(start_deg)
    if abs(turn) < 1e-9:
        raise ValueError("an arc must turn")
    n = max(1, math.ceil(abs(turn) / 90.0 - 1e-9))
    step = math.radians(turn / n)
    k = 4.0 / 3.0 * math.tan(step / 4.0)  # handle length on the unit circle (signed)
    cx, cy = float(centre[0]), float(centre[1])
    out: list[Anchor] = []
    for i in range(n + 1):
        a = math.radians(start_deg) + i * step
        p = (cx + radius_x * math.cos(a), cy + ry * math.sin(a))
        # The unit tangent along increasing angle, scaled to the ellipse.
        t = (-math.sin(a) * radius_x * k, math.cos(a) * ry * k)
        hin: Point = (0.0, 0.0) if i == 0 else (-t[0], -t[1])
        hout: Point = (0.0, 0.0) if i == n else (t[0], t[1])
        kind: NodeKind = first if i == 0 else last if i == n else "smooth"
        out.append(Anchor(p, hin, hout, kind))
    return out


def join(*pieces: Sequence[Anchor]) -> list[Anchor]:
    """Pieces joined end to start: where one ends at the next one's first point, the two
    anchors become one (the incoming handle of the first, the outgoing of the second;
    smooth when both handles lie on one line, else a corner).

    Raises
    ------
    ValueError
        When a piece does not start where the one before ends (within 1 um).
    """
    out: list[Anchor] = []
    for piece in pieces:
        piece = list(piece)
        if not piece:
            continue
        if out:
            a, b = out[-1], piece[0]
            if math.dist(a.point, b.point) > 1e-6:
                raise ValueError("each piece must start where the one before ends")
            hin, hout = np.asarray(a.handle_in), np.asarray(b.handle_out)
            cross = float(hin[0] * hout[1] - hin[1] * hout[0])
            scale = float(np.linalg.norm(hin) * np.linalg.norm(hout))
            smooth = scale > 0.0 and abs(cross) <= 1e-9 * scale and float(hin @ hout) < 0
            kind: NodeKind = "smooth" if smooth else "corner"
            out[-1] = Anchor(a.point, a.handle_in, b.handle_out, kind)
            piece = piece[1:]
        out.extend(piece)
    return out


def line(points: Sequence[Sequence[float]]) -> list[Anchor]:
    """Corner anchors of straight spans through ``points`` (m)."""
    return [Anchor((float(p[0]), float(p[1])), kind="corner") for p in points]
