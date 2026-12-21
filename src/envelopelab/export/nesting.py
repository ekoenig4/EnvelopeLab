"""Nesting 1:1 template pieces on shared sheets of the print roll (ADR-0082).

The template PDFs give every piece a page of its own (ADR-0038), so a pack prints as
many sheets as it has pieces and the roll between narrow pieces is wasted. With nesting
on, the pack also lays every template page's piece on *nested sheets*: pages exactly as
wide as the print roll, each holding several pieces at 1:1, so fewer sheets (and less
roll) need printing. The per-piece templates are unchanged.

Layout
------
A greedy **skyline bottom-left fill** on a strip of the roll [Burke]_. The usable width
(the roll less :data:`~envelopelab.export.templates.MARGIN` each side) is divided into
columns :data:`NEST_COLUMN` wide. The *skyline* of a sheet is, per column, the lowest
height along the roll at which a new piece may start. A piece's *profile* is, per column,
the lowest and highest point of its cut outline inside that column (exact for the
column, conservative across it: a piece never reaches below its column's low point).
A piece set at column ``s`` and height ``y`` must satisfy, for each column ``k`` it covers,

.. math:: y + \\mathrm{lo}_k \\ge \\mathrm{sky}_{s+k},

so its least height is :math:`y(s) = \\max_k(\\mathrm{sky}_{s+k} - \\mathrm{lo}_k)`. Every
turn of the piece and every column ``s`` is tried; the placement whose top lies lowest
on the roll is taken (ties: the lower start, then the leftmost, then the earlier turn).
The skyline then rises to the piece's top plus the gap, spread :data:`NEST_GAP` to each
side, so any two pieces are at least the gap apart (vertically within a column, across
columns at least the gap's width of columns apart). Space under a piece's overhang is
not reused (the skyline keeps no holes).

Pieces are placed largest first (cut area). A piece goes on the first sheet where it
fits within :attr:`NestSettings.max_length`; else it starts a new sheet.

Turns keep the grain square to the page: 90° (the row height across the roll, the
templates' rule, ADR-0042), 270°, 0° and 180°, each kept only when the page fits the
roll. A tapered gore panel turned 180° against its neighbour interlocks head to tail.
A piece that fits the roll only at a slant is nested at that slant or a half turn from
it. Pieces are never mirrored (their marks and text would read backwards).

Not nested, and so printed from their own template only (listed in the layout and the
pack index, never dropped silently): a piece wider than the roll at any turn, a piece
longer along the roll than a nested sheet may be, and one that fits an empty sheet only
where room is kept on every sheet.

Sheets of paper (ADR-0085) and the room kept on every sheet (ADR-0086)
-----------------------------------------------------------------------
The same fill nests a scale model's pieces on sheets of its paper: ``roll_width`` is the
paper's width across, ``max_length`` its height (or the longest page of a width-only
print size) and ``margin`` the printer's blank border. On the roll and on paper,
``bottom`` is the band at the foot of every sheet that holds its footer and calibration
line across, and ``reserved`` the strip of its calibration line along the page. A
reserved strip raises the empty sheet's skyline over its columns, and the gap's width of
columns to each side, to its top plus the gap; every sheet is at least that long.

References
----------
.. [Burke] E. K. Burke, G. Kendall and G. Whitwell, "A new placement heuristic for the
   orthogonal stock-cutting problem", Operations Research 52(4), 655-671 (2004).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from envelopelab.export.templates import MARGIN, roll_fit, turn_points
from envelopelab.solvers.membrane import FloatArray

#: Clear space between the cut outlines of two nested pieces, m (room to cut the paper
#: templates apart; source: assumed).
NEST_GAP = 0.01
#: Longest nested sheet along the roll by default, m: under the 200 in (14 400 user
#: units) page size every PDF reader shows (ISO 32000-1:2008, Annex C.2; source:
#: datasheet). A pack with a longest page nests up to it instead (ADR-0088).
NEST_MAX_LENGTH = 5.0
#: Column width of the skyline, m: the layout is exact within a column and conservative
#: across it (source: assumed; 5 mm keeps a 60 in roll at about 300 columns).
NEST_COLUMN = 0.005
#: Turns tried for a piece that fits the roll square to the page, deg, in order of
#: preference (ADR-0042 first: the row height across the roll).
SQUARE_TURNS = (90.0, 270.0, 0.0, 180.0)


@dataclass(frozen=True)
class NestSettings:
    """How pieces are nested.

    Attributes
    ----------
    gap : float
        Clear space between the cut outlines of two pieces, m (> 0).
    max_length : float
        Longest nested sheet along the roll, m.
    """

    gap: float = NEST_GAP
    max_length: float = NEST_MAX_LENGTH

    def __post_init__(self) -> None:
        if not self.gap > 0.0:
            raise ValueError("nesting gap must be positive")
        if not self.max_length > 2 * MARGIN:
            raise ValueError("nested sheet length must exceed its margins")


@dataclass(frozen=True)
class NestPlacement:
    """One piece on a nested sheet.

    The piece's outline on the sheet (m, origin at the sheet's lower-left corner, x across
    the roll, y along it) is its outline turned ``angle`` degrees counter-clockwise about
    its own origin, then moved by ``origin``.

    Attributes
    ----------
    name : str
        The piece (key given to :func:`nest`).
    angle : float
        Turn, deg counter-clockwise.
    origin : tuple of float
        Shift after the turn, m.
    """

    name: str
    angle: float
    origin: tuple[float, float]

    def place(self, points: FloatArray) -> FloatArray:
        """``points`` of the piece (m, its own frame) on the sheet, m."""
        out: FloatArray = turn_points(points, self.angle) + np.asarray(self.origin)
        return out


@dataclass(frozen=True)
class NestedSheet:
    """One nested sheet: as wide as the roll, ``length`` m along it."""

    width: float
    length: float
    placements: tuple[NestPlacement, ...]


@dataclass(frozen=True)
class NestLayout:
    """Pieces nested on sheets of the roll (:func:`nest`).

    Attributes
    ----------
    sheets : tuple of NestedSheet
        The nested sheets, in order.
    not_nested : tuple of (str, str)
        Pieces left on their own template page only, with the reason.
    roll_width : float
        Roll width (a scale model: the page width across the printer), m.
    settings : NestSettings
        Gap and sheet length used.
    margin : float
        Blank border round every sheet, m (no piece or label block inside it).
    """

    sheets: tuple[NestedSheet, ...]
    not_nested: tuple[tuple[str, str], ...]
    roll_width: float
    settings: NestSettings
    margin: float = MARGIN

    @property
    def length(self) -> float:
        """Roll used by the nested sheets, m."""
        return float(sum(s.length for s in self.sheets))

    @property
    def placed(self) -> int:
        """Number of pieces on the nested sheets."""
        return sum(len(s.placements) for s in self.sheets)


def piece_turns(cut: FloatArray, roll_width: float, margin: float = MARGIN) -> tuple[float, ...]:
    """Turns (deg) at which a piece with cut outline ``cut`` (m) may be nested on a roll
    (or sheet of paper) ``roll_width`` m wide with ``margin`` m blank each side, in order
    of preference (module docstring); empty when it is wider than the room at any turn."""
    # roll_fit keeps MARGIN each side: give it the same room between the margins.
    room = roll_width - 2 * margin
    fit = roll_fit(cut, room + 2 * MARGIN)
    if fit.oversize:
        return ()
    if fit.angle in (0.0, 90.0):
        return tuple(a for a in SQUARE_TURNS if _span(cut, a)[0] <= room)
    return (fit.angle, fit.angle + 180.0)


def _span(points: FloatArray, angle: float) -> FloatArray:
    out: FloatArray = np.ptp(turn_points(points, angle), axis=0)
    return out


def column_profile(poly: FloatArray, column: float) -> tuple[FloatArray, FloatArray]:
    """Lowest and highest y (m) of a closed polygon inside each column of its width.

    The polygon (m) is taken with its lowest x at 0; column ``k`` spans
    ``[k column, (k + 1) column]``. Inside a column the extremes of a polygon lie at its
    vertices in the column or where its edges cross the column's sides, so both are found
    exactly.

    Parameters
    ----------
    poly : ndarray, shape (n, 2)
        Outline, m (closed implicitly).
    column : float
        Column width, m.

    Returns
    -------
    lo, hi : ndarray, shape (k,)
        Per column, m.
    """
    pts = np.asarray(poly, dtype=np.float64)
    pts = pts - np.array([pts[:, 0].min(), 0.0])
    width = float(pts[:, 0].max())
    n = max(int(math.ceil(width / column - 1e-9)), 1)
    lo = np.full(n, np.inf)
    hi = np.full(n, -np.inf)
    col = np.minimum((pts[:, 0] / column).astype(int), n - 1)
    np.minimum.at(lo, col, pts[:, 1])
    np.maximum.at(hi, col, pts[:, 1])
    # Edge crossings of every column side (boundary b at x = b column, b = 1 .. n - 1).
    a, b = pts, np.roll(pts, -1, axis=0)
    xs = column * np.arange(1, n)
    x0, x1 = a[:, 0][:, None], b[:, 0][:, None]
    lo_x, hi_x = np.minimum(x0, x1), np.maximum(x0, x1)
    cross = (lo_x <= xs[None, :]) & (xs[None, :] <= hi_x) & (hi_x > lo_x)
    with np.errstate(divide="ignore", invalid="ignore"):  # vertical edges: masked out
        t = (xs[None, :] - x0) / (x1 - x0)
        y = a[:, 1][:, None] + t * (b[:, 1] - a[:, 1])[:, None]
    ymin = np.where(cross, y, np.inf).min(axis=0)
    ymax = np.where(cross, y, -np.inf).max(axis=0)
    # Boundary b is the right side of column b - 1 and the left side of column b.
    lo[:-1] = np.minimum(lo[:-1], ymin)
    lo[1:] = np.minimum(lo[1:], ymin)
    hi[:-1] = np.maximum(hi[:-1], ymax)
    hi[1:] = np.maximum(hi[1:], ymax)
    return lo, hi


def _area(poly: FloatArray) -> float:
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)))


@dataclass
class _Shape:
    """A piece at one turn, ready to place: turned outline moved to (0, 0) and its
    profile, raw (for its own columns) and grown by the gap (for the skyline)."""

    angle: float
    shift: FloatArray  # added to the turned outline to bring its corner to (0, 0)
    lo: FloatArray
    top: FloatArray  # hi grown by the gap's width of columns to each side, plus the gap
    height: float


def _shape(
    cut: FloatArray, angle: float, column: float, gap: float, extra: Sequence[FloatArray] = ()
) -> _Shape:
    turned = turn_points(cut, angle)
    lines = [np.asarray(ln, dtype=np.float64) for ln in extra]
    corner = np.vstack([turned, *lines]).min(axis=0)
    # column_profile counts columns from the outline's own left edge: start the frame a
    # whole number of columns left of it, so lines further left (a label block hanging
    # off that side) keep the outline's columns where the outline is.
    left = float(turned[:, 0].min())
    before = int(math.ceil((left - float(corner[0])) / column - 1e-9))
    corner = np.array([left - before * column, float(corner[1])])
    lo, hi = column_profile(turned - corner, column)
    lo = np.concatenate([np.full(before, np.inf), lo])
    hi = np.concatenate([np.full(before, -np.inf), hi])
    lo, hi = _with_lines(lo, hi, [ln - corner for ln in lines], column)
    g = int(math.ceil(gap / column - 1e-9))
    # Column j of ``wide`` is the piece's column j - g; it sees the piece's columns within
    # g of it: hi[j - 2g .. j].
    padded = np.concatenate([np.full(2 * g, -np.inf), hi, np.full(2 * g, -np.inf)])
    wide = np.max(np.lib.stride_tricks.sliding_window_view(padded, 2 * g + 1), axis=1)
    return _Shape(angle, -corner, lo, wide + gap, float(hi.max()))


def _with_lines(
    lo: FloatArray, hi: FloatArray, lines: Sequence[FloatArray], column: float
) -> tuple[FloatArray, FloatArray]:
    """The profile ``lo``, ``hi`` (m) widened to cover open polylines (m, in the same
    frame), each sampled at most a quarter column apart."""
    if not lines:
        return lo, hi
    pts = []
    for ln in lines:
        for a, b in zip(ln[:-1], ln[1:], strict=True):
            n = max(int(math.ceil(float(np.hypot(*(b - a))) / (0.25 * column))), 1)
            pts.append(a + np.linspace(0.0, 1.0, n + 1)[:, None] * (b - a))
    p = np.vstack(pts)
    width = max(len(lo), int(math.ceil(float(p[:, 0].max()) / column - 1e-9)))
    lo = np.concatenate([lo, np.full(width - len(lo), np.inf)])
    hi = np.concatenate([hi, np.full(width - len(hi), -np.inf)])
    col = np.clip((p[:, 0] / column).astype(int), 0, width - 1)
    np.minimum.at(lo, col, p[:, 1])
    np.maximum.at(hi, col, p[:, 1])
    # A column with nothing of the piece in it (a gap between a line and the outline)
    # stays free: low +inf never constrains, high -inf never raises the skyline.
    return lo, hi


@dataclass
class _Sheet:
    sky: FloatArray
    placements: list[NestPlacement]
    top: float


def _best(
    sheet: _Sheet, shape: _Shape, column: float, g: int, limit: float
) -> tuple[float, float, int] | None:
    """Lowest top, its start height and column of ``shape`` on ``sheet`` (None: no room
    within ``limit``)."""
    k = len(shape.lo)
    n = len(sheet.sky)
    if k > n:
        return None
    windows = np.lib.stride_tricks.sliding_window_view(sheet.sky, k)
    y = np.max(windows - shape.lo[None, :], axis=1)
    top = y + shape.height
    ok = top <= limit
    if not ok.any():
        return None
    s = int(np.lexsort((np.arange(len(y)), y, np.where(ok, top, np.inf)))[0])
    return float(top[s]), float(y[s]), s


def nest(
    pieces: Sequence[tuple[str, FloatArray]],
    roll_width: float,
    settings: NestSettings | None = None,
    column: float = NEST_COLUMN,
    extra: Callable[[str, float], Sequence[FloatArray]] | None = None,
    margin: float = MARGIN,
    stock: str = "roll",
    bottom: float | None = None,
    reserved: Sequence[tuple[float, float, float]] = (),
) -> NestLayout:
    """Nest pieces on sheets of the roll (module docstring).

    Parameters
    ----------
    pieces : sequence of (str, ndarray)
        Name (unique) and cut outline (m, shape (n, 2)) of each piece.
    roll_width : float
        Width of the print roll, m.
    settings : NestSettings, optional
        Gap and longest sheet (defaults: :data:`NEST_GAP`, :data:`NEST_MAX_LENGTH`).
    column : float
        Skyline column width, m.
    extra : callable, optional
        ``extra(name, angle)``: polylines (m) drawn with a piece turned ``angle`` deg, in
        the turned piece's frame (its outline turned about its own origin, not moved),
        kept clear of other pieces like its outline (e.g. a band of labels that did not
        fit inside a small piece).
    margin : float
        Blank border round every sheet, m (default
        :data:`~envelopelab.export.templates.MARGIN`; a printer's margin on paper).
    stock : str
        What the sheets are printed on, for the reasons a piece is not nested (``roll``,
        ``paper``).
    bottom : float, optional
        Blank border at the bottom of every sheet (where its footer is printed), m;
        default ``margin``.
    reserved : sequence of (float, float, float)
        Room on every sheet kept clear of pieces (e.g. its calibration line along the
        page): ``(x0, x1, top)``, m from the sheet's lower-left corner; no piece comes
        within the gap of the strip from ``x0`` to ``x1`` below ``top``, and every sheet
        reaches ``top`` plus ``margin``.

    Returns
    -------
    NestLayout
        The sheets, each exactly ``roll_width`` wide and as long as its pieces need plus
        ``margin``; the pieces not nested, with why.
    """
    settings = settings or NestSettings()
    names = [name for name, _cut in pieces]
    if len(set(names)) != len(names):
        raise ValueError("piece names must be unique")
    usable = roll_width - 2 * margin
    if usable <= column:
        raise ValueError("roll width must exceed the page margins")
    if not settings.max_length > 2 * margin + (0.0 if bottom is None else max(bottom - margin, 0)):
        raise ValueError("nested sheet length must exceed its margins")
    n = int(math.floor(usable / column + 1e-9))
    g = int(math.ceil(settings.gap / column - 1e-9))
    limit = settings.max_length - margin
    floor = margin if bottom is None else max(float(bottom), margin)
    wide = f"wider than the {roll_width * 1000:.0f} mm {stock} at any turn"
    not_nested: list[tuple[str, str]] = []
    todo: list[tuple[float, str, list[_Shape]]] = []
    for name, cut in pieces:
        pts = np.asarray(cut, dtype=np.float64)
        turns = piece_turns(pts, roll_width, margin)
        if not turns:
            not_nested.append((name, wide))
            continue
        shapes = [
            _shape(pts, a, column, settings.gap, extra(name, a) if extra else ()) for a in turns
        ]
        shapes = [s for s in shapes if len(s.lo) <= n]
        if not shapes:
            not_nested.append((name, wide))
            continue
        if min(s.height for s in shapes) + floor + margin > settings.max_length:
            not_nested.append(
                (name, f"longer than a nested sheet ({settings.max_length * 1000:.0f} mm)")
            )
            continue
        todo.append((_area(pts), name, shapes))
    todo.sort(key=lambda item: -item[0])  # largest first; stable for equal areas
    sheets: list[_Sheet] = []
    for _a, name, shapes in todo:
        for sheet in sheets:
            if _place(sheet, name, shapes, column, g, limit, margin):
                break
        else:
            # A sheet is at least as long as the strips it keeps (its calibration line).
            start = max([floor, *(top for _x0, _x1, top in reserved)])
            sheet = _Sheet(_floor(n, floor, reserved, margin, column, g, settings.gap), [], start)
            if not _place(sheet, name, shapes, column, g, limit, margin):
                # Only beside the room kept on every sheet does it not fit.
                not_nested.append((name, f"too large for a nested sheet's free room ({stock})"))
                continue
            sheets.append(sheet)
    return NestLayout(
        tuple(NestedSheet(float(roll_width), s.top + margin, tuple(s.placements)) for s in sheets),
        tuple(not_nested),
        float(roll_width),
        settings,
        float(margin),
    )


def _floor(
    n: int,
    floor: float,
    reserved: Sequence[tuple[float, float, float]],
    margin: float,
    column: float,
    g: int,
    gap: float,
) -> FloatArray:
    """The skyline of an empty sheet: ``floor`` (m), raised over each reserved strip to
    its top plus the gap, the gap's width of columns to each side."""
    sky = np.full(n, floor)
    for x0, x1, top in reserved:
        a = max(int(math.floor((x0 - margin) / column)) - g, 0)
        b = min(int(math.ceil((x1 - margin) / column)) + g, n)
        if b > a:
            sky[a:b] = np.maximum(sky[a:b], top + gap)
    return sky


def _place(
    sheet: _Sheet,
    name: str,
    shapes: Sequence[_Shape],
    column: float,
    g: int,
    limit: float,
    margin: float = MARGIN,
) -> bool:
    best: tuple[float, float, int, int] | None = None
    for j, shape in enumerate(shapes):
        hit = _best(sheet, shape, column, g, limit)
        if hit is not None and (best is None or (hit[0], hit[1], hit[2]) < best[:3]):
            best = (*hit, j)
    if best is None:
        return False
    top, y, s, j = best
    shape = shapes[j]
    x0 = margin + s * column
    origin = (float(shape.shift[0] + x0), float(shape.shift[1] + y))
    sheet.placements.append(NestPlacement(name, shape.angle, origin))
    k = len(shape.lo)
    lo_c, hi_c = s - g, s + k + g
    seg = shape.top[max(0, -lo_c) : len(shape.top) - max(0, hi_c - len(sheet.sky))]
    a = max(lo_c, 0)
    sheet.sky[a : a + len(seg)] = np.maximum(sheet.sky[a : a + len(seg)], y + seg)
    sheet.top = max(sheet.top, top)
    return True


def clearances(
    outlines: Sequence[FloatArray],
) -> list[tuple[int, int, float]]:
    """Least distance (m) between every two closed outlines whose boxes come within
    :data:`NEST_GAP` × 10 of each other; 0 when one crosses or holds the other.

    Parameters
    ----------
    outlines : sequence of ndarray, shape (n, 2)
        Outlines on one sheet, m.

    Returns
    -------
    list of (int, int, float)
        Indices of the two outlines and their clearance, m.
    """
    near = 10 * NEST_GAP
    boxes = [(o.min(axis=0), o.max(axis=0)) for o in outlines]
    out = []
    for i in range(len(outlines)):
        for j in range(i + 1, len(outlines)):
            (alo, ahi), (blo, bhi) = boxes[i], boxes[j]
            if np.any(alo > bhi + near) or np.any(blo > ahi + near):
                continue
            a, b = outlines[i], outlines[j]
            if _inside(a[0], b) or _inside(b[0], a) or _crosses(a, b):
                out.append((i, j, 0.0))
                continue
            out.append((i, j, min(_point_ring(a, b), _point_ring(b, a))))
    return out


def _point_ring(points: FloatArray, ring: FloatArray) -> float:
    """Least distance from ``points`` to the edges of the closed ``ring``, m."""
    a, b = ring, np.roll(ring, -1, axis=0)
    d = b - a
    length2 = np.maximum(np.einsum("ij,ij->i", d, d), 1e-300)
    rel = points[:, None, :] - a[None, :, :]
    t = np.clip(np.einsum("pij,ij->pi", rel, d) / length2[None, :], 0.0, 1.0)
    near = a[None, :, :] + t[:, :, None] * d[None, :, :]
    return float(np.sqrt(((points[:, None, :] - near) ** 2).sum(axis=2)).min())


def _inside(point: FloatArray, ring: FloatArray) -> bool:
    """Even-odd test of ``point`` in the closed ``ring``."""
    x, y = float(point[0]), float(point[1])
    a, b = ring, np.roll(ring, -1, axis=0)
    straddle = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return bool(np.count_nonzero(straddle & (x < xc)) % 2)


def _crosses(p: FloatArray, q: FloatArray) -> bool:
    """True when an edge of ring ``p`` properly crosses an edge of ring ``q``."""
    a1, a2 = p, np.roll(p, -1, axis=0)
    b1, b2 = q, np.roll(q, -1, axis=0)

    def orient(o: FloatArray, u: FloatArray, v: FloatArray) -> FloatArray:
        out: FloatArray = (u[..., 0] - o[..., 0]) * (v[..., 1] - o[..., 1]) - (
            u[..., 1] - o[..., 1]
        ) * (v[..., 0] - o[..., 0])
        return out

    pa, pb = a1[:, None, :], a2[:, None, :]
    qa, qb = b1[None, :, :], b2[None, :, :]
    d1 = orient(qa, qb, pa)
    d2 = orient(qa, qb, pb)
    d3 = orient(pa, pb, qa)
    d4 = orient(pa, pb, qb)
    return bool(np.any((d1 * d2 < 0) & (d3 * d4 < 0)))
