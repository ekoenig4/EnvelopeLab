"""Placing text on a 1:1 template piece so that every label is legible (ADR-0083).

A label is a horizontal line (or block of lines) of Helvetica text. Its *box* runs from
its baseline's start less :data:`~envelopelab.report.pdf.TEXT_DESCENT` of its size to its
end plus :data:`~envelopelab.report.pdf.TEXT_ASCENT`, its width measured from the font's
advance widths (:func:`envelopelab.report.pdf.text_width`). A label is legible on a piece
when its box

* lies inside the piece's cut outline (so a neighbouring piece on a nested sheet, or the
  scissors, never crosses it);
* is clear of every other label and every line drawn on the page (outlines, marks,
  dimension and calibration lines, arrows), by :data:`TEXT_CLEARANCE`;
* is at least :data:`MIN_TEXT_PT` high.

:class:`Placer` finds such a place for a box of a given size as near as it can to where
it is wanted. It scans horizontal bands of the box's height outward from the wanted
height; in each band the free stretches are the piece's interior across the whole band
less the boxes and lines already placed, and the box goes in the stretch nearest the
wanted point. Inside a band with no outline vertex the outline's edges are straight, so
the interior across the band is the intersection of the interiors along the band's top
and bottom and along each vertex inside it.

All coordinates are points (1/72 in) in the page's frame.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from envelopelab.report.pdf import TEXT_ASCENT, TEXT_DESCENT, text_width
from envelopelab.solvers.membrane import FloatArray

#: Smallest text on a 1:1 template, pt (2.8 mm: read at arm's length on the cutting
#: table; source: assumed).
MIN_TEXT_PT = 8.0
#: Clear space round every label, pt (about 0.7 mm; source: assumed).
TEXT_CLEARANCE = 2.0
#: Extra clear space round a placed block as a fraction of its height (source: assumed:
#: keeps a 60 pt title about 10 pt off the nearest line).
BLOCK_CLEARANCE = 0.15

Box = tuple[float, float, float, float]  # x0, y0, x1, y1, pt


def text_box(x: float, y: float, text: str, size: float, bold: bool = False) -> Box:
    """Box (pt) of one line of text with its baseline starting at ``(x, y)`` (pt)."""
    return (
        x,
        y - TEXT_DESCENT * size,
        x + text_width(text, size, bold),
        y + TEXT_ASCENT * size,
    )


def line_height(size: float) -> float:
    """Height of a line of text of ``size`` pt, pt (its box, without spacing)."""
    return (TEXT_ASCENT + TEXT_DESCENT) * size


def wrap(text: str, size: float, bold: bool, width: float) -> list[str]:
    """``text`` broken at spaces into lines no wider than ``width`` pt where it can be (a
    single word wider than ``width`` stays whole on its own line)."""
    words = text.split(" ")
    lines: list[str] = []
    for word in words:
        if lines and text_width(f"{lines[-1]} {word}", size, bold) <= width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def boxes_overlap(a: Box, b: Box, gap: float = 0.0) -> bool:
    """True when boxes ``a`` and ``b`` come closer than ``gap`` (pt)."""
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def segments_hit_box(segments: FloatArray, box: Box) -> npt.NDArray[np.bool_]:
    """Which of ``segments`` (shape (n, 2, 2), pt) pass through the open ``box`` (pt):
    boolean array, shape (n,) (Liang-Barsky clipping)."""
    if len(segments) == 0:
        return np.zeros(0, dtype=bool)
    p0 = segments[:, 0, :]
    d = segments[:, 1, :] - p0
    t0 = np.zeros(len(segments))
    t1 = np.ones(len(segments))
    ok = np.ones(len(segments), dtype=bool)
    x0, y0, x1, y1 = box
    for axis, lo, hi in ((0, x0, x1), (1, y0, y1)):
        dd = d[:, axis]
        pp = p0[:, axis]
        flat = np.abs(dd) < 1e-12
        ok &= ~(flat & ((pp <= lo) | (pp >= hi)))
        with np.errstate(divide="ignore", invalid="ignore"):
            ta = (lo - pp) / dd
            tb = (hi - pp) / dd
        enter = np.where(flat, -np.inf, np.minimum(ta, tb))
        leave = np.where(flat, np.inf, np.maximum(ta, tb))
        t0 = np.maximum(t0, enter)
        t1 = np.minimum(t1, leave)
    out: npt.NDArray[np.bool_] = ok & (t0 < t1)
    return out


def polygon_segments(points: FloatArray, closed: bool = True) -> FloatArray:
    """The segments (shape (n, 2, 2)) of a polyline, closed by default."""
    pts = np.asarray(points, dtype=np.float64)
    ends = np.roll(pts, -1, axis=0) if closed else pts[1:]
    starts = pts if closed else pts[:-1]
    out: FloatArray = np.stack([starts, ends], axis=1)
    return out


def interior(
    poly: FloatArray, y: float, ends: FloatArray | None = None
) -> list[tuple[float, float]]:
    """Stretches of the horizontal line at ``y`` inside the closed polygon ``poly`` (even
    and odd crossings), from left to right. ``ends``: ``poly`` rolled back by one point
    (each edge's end), when the caller has it already."""
    a, b = poly, np.roll(poly, -1, axis=0) if ends is None else ends
    straddle = (a[:, 1] > y) != (b[:, 1] > y)
    if not straddle.any():
        return []
    a, b = a[straddle], b[straddle]
    xs = np.sort(a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1]))
    return [(float(xs[k]), float(xs[k + 1])) for k in range(0, len(xs) - 1, 2)]


def _band_interiors(
    starts: FloatArray, ends: FloatArray, ys: Sequence[float]
) -> list[list[tuple[float, float]]]:
    """:func:`interior` at every ``y`` of ``ys`` at once, for the polygon edges from
    ``starts`` to ``ends`` (shape (n, 2) each; the same arithmetic per edge)."""
    y = np.asarray(ys, dtype=np.float64)[:, None]
    ay, by = starts[:, 1], ends[:, 1]
    straddle = (ay > y) != (by > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = starts[:, 0] + (y - ay) * (ends[:, 0] - starts[:, 0]) / (by - ay)
    x = np.sort(np.where(straddle, x, np.inf), axis=1)
    counts = straddle.sum(axis=1)
    out = []
    for row, n in zip(x.tolist(), counts.tolist(), strict=True):
        out.append([(row[k], row[k + 1]) for k in range(0, n - 1, 2)])
    return out


def _intersect(
    a: list[tuple[float, float]], b: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    out = []
    for lo, hi in a:
        for lo2, hi2 in b:
            left, right = max(lo, lo2), min(hi, hi2)
            if right > left:
                out.append((left, right))
    return out


def _subtract(
    spans: list[tuple[float, float]], cut: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    for lo, hi in cut:
        nxt = []
        for a, b in spans:
            if hi <= a or lo >= b:
                nxt.append((a, b))
                continue
            if lo > a:
                nxt.append((a, lo))
            if hi < b:
                nxt.append((hi, b))
        spans = nxt
    return spans


@dataclass
class Placer:
    """Free room on one piece: its cut outline (pt) less what is placed on it.

    Attributes
    ----------
    outline : ndarray, shape (n, 2)
        Cut outline of the piece, pt.
    clearance : float
        Clear space kept round every box placed, pt.
    """

    outline: FloatArray
    clearance: float = TEXT_CLEARANCE

    def __post_init__(self) -> None:
        self.outline = np.asarray(self.outline, dtype=np.float64)
        self.boxes: list[Box] = []
        self._segments: list[FloatArray] = [polygon_segments(self.outline)]
        self._seg_cache: FloatArray | None = None
        # Each outline edge's end, and the placed lines' lowest and highest y (pt): the
        # free-room scan asks for them many times per label.
        self._ends = np.roll(self.outline, -1, axis=0)
        self._edge_lo = np.minimum(self.outline[:, 1], self._ends[:, 1])
        self._edge_hi = np.maximum(self.outline[:, 1], self._ends[:, 1])
        self._seg_y: tuple[FloatArray, FloatArray] | None = None
        lo, hi = self.outline.min(axis=0), self.outline.max(axis=0)
        self.bounds: Box = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))

    @property
    def segments(self) -> FloatArray:
        """Every line placed (the outline's edges first), shape (n, 2, 2), pt."""
        if self._seg_cache is None:
            self._seg_cache = np.concatenate(self._segments, axis=0)
            self._seg_y = None
        return self._seg_cache

    def _segment_ys(self) -> tuple[FloatArray, FloatArray]:
        """Lowest and highest y of every line placed (:attr:`segments`), pt."""
        segs = self.segments
        if self._seg_y is None:
            self._seg_y = (
                np.minimum(segs[:, 0, 1], segs[:, 1, 1]),
                np.maximum(segs[:, 0, 1], segs[:, 1, 1]),
            )
        return self._seg_y

    def add_lines(self, segments: FloatArray) -> None:
        """Mark lines (shape (n, 2, 2), pt) as drawn: no label may cross them."""
        segs = np.asarray(segments, dtype=np.float64).reshape(-1, 2, 2)
        if len(segs):
            self._segments.append(segs)
            self._seg_cache = None

    def add_box(self, box: Box) -> None:
        """Mark ``box`` (pt) as taken."""
        self.boxes.append(box)

    def snapshot(self) -> tuple[int, int]:
        """A mark to :meth:`restore` to (what is placed so far)."""
        return len(self.boxes), len(self._segments)

    def restore(self, mark: tuple[int, int]) -> None:
        """Forget everything placed since :meth:`snapshot` returned ``mark``."""
        del self.boxes[mark[0] :]
        del self._segments[mark[1] :]
        self._seg_cache = None

    def fits(self, box: Box) -> bool:
        """True when ``box`` (pt) is inside the outline and clear of everything placed."""
        c = self.clearance
        x0, y0, x1, y1 = box[0] - c, box[1] - c, box[2] + c, box[3] + c
        return any(lo <= x0 + 1e-9 and x1 <= hi + 1e-9 for lo, hi in self._free(y0, y1))

    def _free(self, y0: float, y1: float) -> list[tuple[float, float]]:
        """Free stretches across the whole band ``y0`` to ``y1`` (pt)."""
        # Only the outline's edges that reach the band can cross a line across it.
        reach = (self._edge_hi > y0) & (self._edge_lo <= y1)
        poly, ends = self.outline[reach], self._ends[reach]
        ys = [y0, y1]
        ys += [float(v) for v in poly[(poly[:, 1] > y0) & (poly[:, 1] < y1), 1]]
        rows = _band_interiors(poly, ends, ys)
        spans = rows[0]
        for row in rows[1:]:
            if not spans:
                return []
            spans = _intersect(spans, row)
        if not spans:
            return []
        blocked = [(b[0], b[2]) for b in self.boxes if b[1] < y1 and b[3] > y0]
        segs = self.segments
        lo_y, hi_y = self._segment_ys()
        near = (hi_y >= y0) & (lo_y <= y1)
        # The outline's own edges bound the interior already; every other line in the band
        # blocks the stretch of x it covers inside the band.
        n_out = len(self.outline)
        near[:n_out] = False
        if near.any():
            s = segs[near]
            ax, ay, bx, by = s[:, 0, 0], s[:, 0, 1], s[:, 1, 0], s[:, 1, 1]
            flat = np.abs(by - ay) < 1e-9
            dy = np.where(flat, 1.0, by - ay)
            ta = np.clip((y0 - ay) / dy, 0.0, 1.0)
            tb = np.clip((y1 - ay) / dy, 0.0, 1.0)
            xa = np.where(flat, ax, ax + ta * (bx - ax))
            xb = np.where(flat, bx, ax + tb * (bx - ax))
            lo, hi = np.minimum(xa, xb), np.maximum(xa, xb)
            blocked += zip(lo.tolist(), hi.tolist(), strict=True)
        return _subtract(spans, sorted(blocked))

    def find(
        self,
        width: float,
        height: float,
        near: tuple[float, float],
        reach: float | None = None,
    ) -> tuple[float, float] | None:
        """Lower-left corner (pt) of a free place for a ``width`` x ``height`` box (pt)
        whose centre is as near ``near`` (pt) as the scan finds, or None.

        Bands are tried outward from ``near``'s height in steps of a third of the box
        (at least 1 pt); ``reach`` (pt) limits how far the centre may move (default:
        anywhere on the piece). Large blocks keep more room round them
        (:data:`BLOCK_CLEARANCE` of their height) so big text never sits hard on a line.
        """
        c = max(self.clearance, BLOCK_CLEARANCE * height)
        w, h = width + 2 * c, height + 2 * c
        bx0, by0, bx1, by1 = self.bounds
        if w > bx1 - bx0 or h > by1 - by0:
            return None
        step = max(h / 3.0, 1.0)
        cy = near[1] - h / 2
        lo_y, hi_y = by0, by1 - h
        if reach is not None:
            lo_y, hi_y = max(lo_y, cy - reach), min(hi_y, cy + reach)
        k_max = int(math.ceil(max(cy - lo_y, hi_y - cy, 0.0) / step)) + 1
        for k in range(2 * k_max + 1):
            off = (k + 1) // 2 * step * (1 if k % 2 else -1)
            y = cy + off
            if y < lo_y - 1e-9 or y > hi_y + 1e-9:
                continue
            best: float | None = None
            want = near[0] - w / 2
            for a, b in self._free(y, y + h):
                if b - a < w:
                    continue
                x = min(max(want, a), b - w)
                if reach is not None and math.hypot(x - want, off) > reach:
                    continue
                if best is None or abs(x - want) < abs(best - want):
                    best = x
            if best is not None:
                return best + c, y + c
        return None


def place_lines(
    placer: Placer,
    lines: Sequence[str],
    size: float,
    bold: bool,
    near: tuple[float, float],
    reach: float | None = None,
    leading: float = 1.25,
) -> tuple[list[tuple[float, float, str]], Box] | None:
    """Place a block of centred lines of text as near ``near`` (pt) as fits; returns the
    baseline start of each line and the block's box (marked as taken), or None."""
    widths = [text_width(t, size, bold) for t in lines]
    w = max(widths)
    pitch = leading * size
    h = line_height(size) + pitch * (len(lines) - 1)
    at = placer.find(w, h, near, reach)
    if at is None:
        return None
    x0, y0 = at
    box: Box = (x0, y0, x0 + w, y0 + h)
    placer.add_box(box)
    top = y0 + h - TEXT_ASCENT * size
    out = [
        (x0 + (w - tw) / 2, top - j * pitch, t)
        for j, (t, tw) in enumerate(zip(lines, widths, strict=True))
    ]
    return out, box


def straddle_spot(
    outline: FloatArray,
    width: float,
    height: float,
    taken: Sequence[Box],
    lines: FloatArray,
    near: tuple[float, float],
    gap: float = TEXT_CLEARANCE,
) -> tuple[float, float, float]:
    """Lower-left corner (pt) of a ``width`` x ``height`` block (pt) that hangs as little
    as it can past the cut ``outline`` (pt), and that spot's cost (pt², below).

    The block may cross the outline but never comes within ``gap`` of a ``taken`` box. On
    a raster of the region round the piece, each spot costs the block's area outside the
    outline, plus its area outside the outline's bounding box again (the page grows by
    that), plus three times the area it covers of the feature ``lines`` (shape (n, 2, 2):
    they would be hidden under the text); ties go to the spot nearest ``near``.
    """
    pts = np.asarray(outline, dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    pad = 4.0 * gap
    x_lo, y_lo = float(lo[0]) - width - pad, float(lo[1]) - height - pad
    x_hi, y_hi = float(hi[0]) + width + pad, float(hi[1]) + height + pad
    step = max(1.0, max(x_hi - x_lo, y_hi - y_lo) / 400.0)
    nx = int(math.ceil((x_hi - x_lo) / step))
    ny = int(math.ceil((y_hi - y_lo) / step))
    xs = x_lo + (np.arange(nx) + 0.5) * step
    ys = y_lo + (np.arange(ny) + 0.5) * step
    inside = np.zeros((ny, nx), dtype=bool)
    for j, y in enumerate(ys):
        for a, b in interior(pts, float(y)):
            inside[j, (xs >= a) & (xs <= b)] = True
    in_box = (
        (xs[None, :] >= lo[0])
        & (xs[None, :] <= hi[0])
        & (ys[:, None] >= lo[1])
        & (ys[:, None] <= hi[1])
    )
    cost = (~inside).astype(np.float64) + (~in_box).astype(np.float64)
    hidden = np.zeros((ny, nx), dtype=bool)
    for (ax, ay), (bx, by) in np.asarray(lines, dtype=np.float64).reshape(-1, 2, 2):
        n = int(math.ceil(math.hypot(bx - ax, by - ay) / (0.5 * step))) + 1
        t = np.linspace(0.0, 1.0, n)
        ix = ((ax + t * (bx - ax) - x_lo) / step).astype(int)
        iy = ((ay + t * (by - ay) - y_lo) / step).astype(int)
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        hidden[iy[ok], ix[ok]] = True
    cost += 3.0 * hidden

    def window_sums(grid: FloatArray, kw: int, kh: int) -> FloatArray:
        c = np.zeros((grid.shape[0] + 1, grid.shape[1] + 1))
        c[1:, 1:] = grid.cumsum(axis=0).cumsum(axis=1)
        out: FloatArray = c[kh:, kw:] - c[:-kh, kw:] - c[kh:, :-kw] + c[:-kh, :-kw]
        return out

    kw = max(1, int(math.ceil(width / step)))
    kh = max(1, int(math.ceil(height / step)))
    total = window_sums(cost, kw, kh)  # spot (j, i): cells j..j+kh-1, i..i+kw-1
    # A spot is the block's lower-left corner at a cell's lower-left corner.
    corner_x = x_lo + np.arange(total.shape[1]) * step
    corner_y = y_lo + np.arange(total.shape[0]) * step
    bad = np.zeros(total.shape, dtype=bool)
    for box in taken:
        cx = (corner_x > box[0] - gap - width) & (corner_x < box[2] + gap)
        cy = (corner_y > box[1] - gap - height) & (corner_y < box[3] + gap)
        bad[np.ix_(cy, cx)] = True
    dist = np.hypot(
        corner_x[None, :] + width / 2 - near[0], corner_y[:, None] + height / 2 - near[1]
    )
    score = total * step * step + 1e-3 * dist
    score[bad] = np.inf
    row, col = (int(v) for v in np.unravel_index(int(np.argmin(score)), score.shape))
    return float(corner_x[col]), float(corner_y[row]), float(score[row, col])
