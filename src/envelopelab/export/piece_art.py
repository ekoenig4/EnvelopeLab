"""The drawing of one 1:1 template piece, with every label placed legibly (ADR-0083).

A piece is drawn in its *turned frame*: its sheet coordinates turned by the page's turn
and scaled to points (no shift), so the same drawing is replayed on its own template page
and on a nested sheet (:mod:`envelopelab.export.templates`) by moving it.

The cut and sewn outlines, the feature marks (footprint lines, holes, ticks, match-mark
crosses) and the blue finished-dimension lines are drawn where the geometry puts them;
the dimension lines lie inside the sewn outline. Every label is then placed with
:class:`envelopelab.export.page_layout.Placer`, inside the cut outline and clear of
every line and every other label, at :data:`~envelopelab.export.page_layout.MIN_TEXT_PT`
or more: first the labels tied to a feature (match-mark numbers, shape names, sewing
directions, dimension values) near it, with a thin leader line when moved off it; then the
header, the colour line, the notes, the big title, the two calibration lines, the warp
arrow, the cut and size lines and the legend, each as near its usual place as fits. A
long line is wrapped and a large one shrunk (never below the minimum) before it is moved
off the piece.

When any of the header, colour line, notes, title, calibration lines or warp arrow does
not fit inside the piece (an arbitrary shape may have no room for it), that pass is
undone (ADR-0084): the calibration lines and the warp arrow are tried inside again, then
the feature labels, and everything else essential goes in one *label block*: the
smallest box that holds it, packed at the minimum text sizes, placed where the least of
it hangs past the cut line and the page grows least, clear of every label (it may cross
the cut line). Every line of text in the block has a white backing, and the cut and sewn
lines are drawn again over the block so they run on unbroken. Only the legend and the
repeated cut and size lines are left out rather than moved there. The block is part of
the piece's footprint when it is nested. On a nested sheet (of the roll or of a scale
model's paper) the piece has no calibration lines of its own: the sheet's one pair
serves all its pieces (ADR-0086).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from envelopelab.export.page_layout import (
    MIN_TEXT_PT,
    Box,
    Placer,
    line_height,
    place_lines,
    polygon_segments,
    segments_hit_box,
    wrap,
)
from envelopelab.report.pdf import TEXT_ASCENT, TEXT_DESCENT, text_width
from envelopelab.solvers.membrane import FloatArray

if TYPE_CHECKING:
    from envelopelab.export.templates import TemplatePage

PT_PER_M = 72.0 / 0.0254
BLACK = (0.0, 0.0, 0.0)
GREY = (0.35, 0.38, 0.42)
RED = (0.8, 0.1, 0.1)
BLUE = (0.11, 0.37, 0.71)
#: Calibration lengths tried, longest first, m.
CAL_LENGTHS = (0.5, 0.3, 0.2, 0.1)


class Recorder:
    """Canvas calls recorded in the turned frame, replayed moved onto a page."""

    def __init__(self) -> None:
        self.ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def text(self, x: float, y: float, text: str, size: float, **kw: Any) -> None:
        self.ops.append(("text", (x, y, text, size), kw))

    def line(self, x0: float, y0: float, x1: float, y1: float, **kw: Any) -> None:
        self.ops.append(("line", (x0, y0, x1, y1), kw))

    def polygon(self, points: Sequence[tuple[float, float]], **kw: Any) -> None:
        self.ops.append(("polygon", (list(points),), kw))

    def rect(self, x: float, y: float, w: float, h: float, **kw: Any) -> None:
        self.ops.append(("rect", (x, y, w, h), kw))

    def comment(self, text: str) -> None:
        self.ops.append(("comment", (text,), {}))

    def replay(self, canvas: Any, dx: float, dy: float) -> None:
        """Draw every call on ``canvas``, moved by ``(dx, dy)`` pt."""
        for kind, args, kw in self.ops:
            if kind == "text":
                x, y, text, size = args
                canvas.text(x + dx, y + dy, text, size=size, **kw)
            elif kind == "line":
                x0, y0, x1, y1 = args
                canvas.line(x0 + dx, y0 + dy, x1 + dx, y1 + dy, **kw)
            elif kind == "polygon":
                canvas.polygon([(x + dx, y + dy) for x, y in args[0]], **kw)
            elif kind == "rect":
                x, y, w, h = args
                canvas.rect(x + dx, y + dy, w, h, **kw)
            else:
                canvas.comment(args[0])


@dataclass
class PieceArt:
    """A piece's drawing in its turned frame (pt).

    Attributes
    ----------
    angle : float
        Turn, deg.
    outline : ndarray
        Cut outline, turned frame, pt.
    frame : Box
        Everything drawn: the outline's box and the label block, pt.
    band : Box or None
        The label block (the essentials that did not fit inside the piece), pt.
    recorder : Recorder
        The drawing.
    """

    angle: float
    outline: FloatArray
    frame: Box
    band: Box | None
    recorder: Recorder = field(repr=False)

    def band_outline(self) -> FloatArray | None:
        """The label block as a closed polyline in the turned frame, m (None: no block)."""
        if self.band is None:
            return None
        x0, y0, x1, y1 = (v / PT_PER_M for v in self.band)
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])


def _turn(points: FloatArray, angle: float) -> FloatArray:
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    pts = np.asarray(points, dtype=np.float64)
    out: FloatArray = np.column_stack(
        [c * pts[:, 0] - s * pts[:, 1], s * pts[:, 0] + c * pts[:, 1]]
    )
    return out * PT_PER_M


def piece_art(
    tpage: TemplatePage, angle: float, roll_width: float, calibrate: bool = True
) -> PieceArt:
    """The drawing of ``tpage``'s piece turned ``angle`` deg (module docstring); cached on
    the sheet, so a piece laid at the same turn is laid out once.

    Parameters
    ----------
    tpage : TemplatePage
        The piece, its title, the markings drawn over it and its notes.
    angle : float
        Turn on the page, deg counter-clockwise.
    roll_width : float
        Print roll width, m (bounds the width of a label block).
    calibrate : bool
        Draw the piece's own calibration lines (default: a template page). False for a
        piece on a nested sheet, whose one pair of calibration lines serves every piece
        on it (ADR-0086).
    """
    sheet = tpage.sheet
    key = (
        tpage.title,
        tuple(tpage.notes),
        tuple(o.source or o.label for o in tpage.overlays),
        tpage.gore,
        round(float(angle), 6),
        round(float(roll_width), 6),
        bool(calibrate),
    )
    cache: dict[Any, PieceArt] = sheet.__dict__.setdefault("_art_cache", {})
    hit = cache.get(key)
    if hit is None:
        hit = cache[key] = _piece_art(tpage, float(angle), float(roll_width), bool(calibrate))
    return hit


@dataclass
class _Pending:
    """An essential label that did not fit inside the piece (drawn in the label block)."""

    kind: str  # "text", "cal", "calv", "warp", "colour"
    lines: list[str] = field(default_factory=list)
    size: float = MIN_TEXT_PT
    bold: bool = False
    color: tuple[float, float, float] = BLACK
    extra: Any = None


@dataclass
class _Anchored:
    """A label tied to a feature at ``at`` (pt): a mark's number, a marking's name (with
    its mark symbol), a sewing direction or a dimension value."""

    text: str
    size: float
    bold: bool
    color: tuple[float, float, float]
    at: tuple[float, float]
    symbol: str | None = None


def _piece_art(
    tpage: TemplatePage, angle: float, roll_width: float, calibrate: bool = True
) -> PieceArt:
    from envelopelab.export.build_pack import MM, calibration_label
    from envelopelab.export.templates import (
        FEATURE_STYLES,
        MARGIN,
        MAX_NOTES,
        SEW_DASH,
        TRIM_DASH,
        Overlay,
        _has_marks,
        _label_point,
        _symbol,
        dimension_lines,
        dimensions,
    )

    sheet = tpage.sheet
    rec = Recorder()

    def p(x: float, y: float) -> tuple[float, float]:
        ((px, py),) = _turn(np.array([[x, y]]), angle)
        return float(px), float(py)

    def pts(a: FloatArray) -> list[tuple[float, float]]:
        return [(float(x), float(y)) for x, y in _turn(np.asarray(a, dtype=np.float64), angle)]

    outline = _turn(sheet.cut, angle)
    placer = Placer(outline)
    lo_o, hi_o = outline.min(axis=0), outline.max(axis=0)
    x0p, y0p, x1p, y1p = float(lo_o[0]), float(lo_o[1]), float(hi_o[0]), float(hi_o[1])
    span_x, span_y = x1p - x0p, y1p - y0p
    cx, cy = (x0p + x1p) / 2, (y0p + y1p) / 2
    # Text scales with the piece so that it reads on a sheet a metre or more across.
    page_min = min(span_x, span_y) + 2 * MARGIN * PT_PER_M
    u = min(max(page_min / 400.0, 1.0), 12.0)

    def size(k: float) -> float:
        return max(k * u, MIN_TEXT_PT)

    # Lines drawn where the geometry puts them; no label may cross them.
    def draw_poly(points: list[tuple[float, float]], closed: bool = True, **kw: Any) -> None:
        rec.polygon(points, closed=closed, **kw)
        if closed:
            placer.add_lines(polygon_segments(np.array(points)))
        elif len(points) > 1:
            placer.add_lines(polygon_segments(np.array(points), closed=False))

    def draw_line(a: tuple[float, float], b: tuple[float, float], **kw: Any) -> None:
        rec.line(a[0], a[1], b[0], b[1], **kw)
        placer.add_lines(np.array([[a, b]]))

    cut_pts, sew_pts = pts(sheet.cut), pts(sheet.finished)
    rec.polygon(cut_pts, stroke=BLACK, width=1.0)
    draw_poly(sew_pts, stroke=GREY, width=0.7, dash=SEW_DASH)
    # Lines past this mark are features: a label block should not hide them.
    n_frame = placer.snapshot()[1]
    ang = np.linspace(0.0, 2 * math.pi, 73)
    overlays = [Overlay("", sheet.lines, sheet.holes, sheet.hole_cuts, sheet.marks, sheet.ticks)]
    overlays += tpage.overlays
    # Each marking with something to draw gets its own line pattern and mark symbol, so
    # the shapes on one panel are told apart in black and white (ADR-0074).
    styled = [ov for ov in overlays if _has_marks(ov)]
    anchored: list[_Anchored] = []
    off_piece: list[str] = []
    for k, ov in enumerate(styled):
        dash, symbol = FEATURE_STYLES[k % len(FEATURE_STYLES)]
        for ln in ov.lines:
            draw_poly(pts(ln), closed=False, stroke=RED, width=1.1, dash=dash)
        for x, y, r in ov.holes:  # the finished edge of a feed hole, in the pattern
            ring = np.column_stack((x + r * np.cos(ang), y + r * np.sin(ang)))
            draw_poly(pts(ring), stroke=RED, width=0.9, dash=dash)
        for x, y, r in ov.hole_cuts:  # where the hole is cut: solid
            if r > 0.0:
                ring = np.column_stack((x + r * np.cos(ang), y + r * np.sin(ang)))
                draw_poly(pts(ring), stroke=BLACK, width=0.8)
        for seg in ov.ticks:
            a, b = pts(seg)
            draw_line(a, b, color=RED, width=0.9)
        for ln in ov.trims:
            draw_poly(pts(ln), closed=False, stroke=BLACK, width=1.6, dash=TRIM_DASH)
        arm = 4 * u
        for x, y, text in ov.marks:
            mx, my = p(x, y)
            if not (x0p - arm <= mx <= x1p + arm and y0p - arm <= my <= y1p + arm):
                # Off the piece (and off the page): name it rather than draw a leader to
                # nowhere, so the design can be checked.
                off_piece.append(text)
                continue
            _symbol(rec, symbol, mx, my, arm)
            placer.add_box((mx - arm, my - arm, mx + arm, my + arm))
            anchored.append(_Anchored(text, size(3), False, RED, (mx, my)))
        if ov.label and (ov.lines or ov.marks or ov.holes):
            # On its line, else among its marks, else beside its feed hole (a panel that
            # only has a shape's hole still says whose it is).
            if ov.lines:
                source = ov.lines
            elif ov.marks:
                source = [np.asarray([(a, b) for a, b, _t in ov.marks])]
            else:
                source = [np.asarray([(x, y - 1.15 * r) for x, y, r in ov.holes])]
            centre = (
                np.asarray(ov.label_at)
                if ov.label_at is not None
                else _label_point(np.vstack(source), sheet.finished)
            )
            at = p(float(centre[0]), float(centre[1]))
            anchored.append(_Anchored(ov.label.upper(), size(4), True, RED, at, symbol))
    for x, y, text in sheet.texts:
        anchored.append(_Anchored(text, size(3), False, BLACK, p(x, y)))
    for _name, value, seg in dimension_lines(sheet):
        a, b = pts(seg)
        draw_line(a, b, color=BLUE, width=0.8)
        tick = 3 * u
        dx_, dy_ = b[0] - a[0], b[1] - a[1]
        n_ = math.hypot(dx_, dy_) or 1.0
        nx_, ny_ = -dy_ / n_ * tick, dx_ / n_ * tick
        for ex, ey in (a, b):  # end ticks: a dimension reads without colour
            draw_line((ex - nx_, ey - ny_), (ex + nx_, ey + ny_), color=BLUE, width=0.8)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        anchored.append(_Anchored(f"{value * MM:.0f} mm", size(4), False, BLUE, mid))

    pending: list[_Pending] = []

    def put(
        text: str,
        s: float,
        bold: bool,
        color: tuple[float, float, float],
        near: tuple[float, float],
        reach: float | None = None,
        floor: float = MIN_TEXT_PT,
    ) -> Box | None:
        """Place ``text`` near ``near``: whole, then wrapped, then smaller (to ``floor``)."""
        while True:
            tries: list[list[str]] = [[text]]
            for frac in (0.8, 0.55, 0.35):
                lines = wrap(text, s, bold, frac * span_x)
                if len(lines) > 1 and lines not in tries:
                    tries.append(lines)
            for lines in tries:
                got = place_lines(placer, lines, s, bold, near, reach)
                if got is not None:
                    for lx, ly, t in got[0]:
                        rec.text(lx, ly, t, s, bold=bold, color=color)
                    return got[1]
            if s <= floor + 1e-9:
                return None
            s = max(floor, s * 0.8)

    # The essentials are placed inside the piece one by one; if any does not fit, that
    # is undone and they all go in one label block straddling the edge instead.
    mark, n_ops = placer.snapshot(), len(rec.ops)

    # 1. Labels tied to a feature: near it, with a leader line when moved off it.
    def put_anchored() -> None:
        for item in anchored:
            text, s, bold, color, (ax, ay) = item.text, item.size, item.bold, item.color, item.at
            w, h = text_width(text, s, bold), line_height(s)
            near = (ax + 0.5 * w + 1.5 * s, ay + 0.5 * h + 1.5 * s)
            box = None
            for reach in (6 * s, 20 * s, None):
                box = _put_anchored(
                    placer, rec, text, s, bold, color, near, (ax, ay), reach, item.symbol
                )
                if box is not None:
                    break
            if box is None:
                pending.append(_Pending("text", [text], s, bold, color))

    put_anchored()
    n_anchored = len(pending)

    # 2. Header, colours and notes near the top of the piece.
    head = sheet.header()
    top = (cx, y1p - 0.12 * span_y)
    hb = put(head, size(4), True, BLACK, top)
    if hb is None:
        pending.append(_Pending("text", [head], size(4), True, BLACK))
    below = top if hb is None else (cx, hb[1] - 2 * size(3))
    line = tpage.colour_line()
    if line:
        rec.comment(f"COLOURS {line}")
        swatches = [c for c, _w in tpage.colours() if c]
        cb = _put_colours(placer, rec, line, swatches, size(3.5), below, span_x)
        if cb is None:
            pending.append(_Pending("colour", [line], size(3.5), True, BLACK, swatches))
        else:
            below = (cx, cb[1] - 2 * size(3))
    warn = (
        [f"CHECK THE DESIGN: match mark {', '.join(off_piece)} falls off this piece"]
        if off_piece
        else []
    )
    # The sheet's first notes (all are in its DXF), after the colour line (ADR-0074).
    notes = [*tpage.notes, *sheet.notes][: MAX_NOTES - (1 if line else 0)]
    for note, tone in [(n, RED) for n in warn] + [(n, GREY) for n in notes]:
        nb = put(note, size(3), False, tone, below)
        if nb is None:
            pending.append(_Pending("text", [note], size(3), False, tone))
        else:
            below = (cx, nb[1] - 2 * size(3))

    # 3. The big title, then the calibration lines and the warp arrow.
    title = tpage.title
    big = min(14.0 * u, 0.6 * span_x / max(text_width(title, 1.0, True), 1e-9))
    tb = put(title, max(big, 2 * MIN_TEXT_PT), True, GREY, (cx, cy), floor=MIN_TEXT_PT)
    if tb is None:
        pending.append(_Pending("text", [title], MIN_TEXT_PT * 1.5, True, GREY))
    cs = size(3)
    if calibrate:
        cal = _put_cal(placer, rec, cs, u, (cx, y0p + 0.22 * span_y), calibration_label, MM)
        if not cal:
            pending.append(_Pending("cal", size=cs))
        calv = _put_calv(placer, rec, cs, u, (cx - 0.22 * span_x, cy), calibration_label, MM)
        if not calv:
            pending.append(_Pending("calv", size=cs))
    lo_f, hi_f = sheet.finished.min(axis=0), sheet.finished.max(axis=0)
    up = _turn(np.array([[0.0, 1.0]]), angle)[0] / PT_PER_M
    mid_x = float(lo_f[0] + hi_f[0]) / 2 + 0.15 * float(hi_f[0] - lo_f[0])
    wnear = p(mid_x, float(lo_f[1]) + 0.5 * float(hi_f[1] - lo_f[1]))
    piece_h = float(hi_f[1] - lo_f[1]) * PT_PER_M
    if not _put_warp(placer, rec, up, size(3.5), u, wnear, piece_h):
        pending.append(_Pending("warp", size=size(3.5), extra=up))

    band = None
    if len(pending) > n_anchored:
        # Undo it all; the calibration lines and the warp arrow are tried inside again
        # first (they read best on the cloth), then the feature labels; the text, and any
        # of those three that still does not fit, go in the block.
        placer.restore(mark)
        del rec.ops[n_ops:]
        pending.clear()
        tb = None
        bs = MIN_TEXT_PT  # the block is as small as legible text allows
        later: list[_Pending] = []
        if calibrate and not _put_cal(
            placer, rec, cs, u, (cx, y0p + 0.22 * span_y), calibration_label, MM
        ):
            later.append(_Pending("cal", size=bs))
        if calibrate and not _put_calv(
            placer, rec, cs, u, (cx - 0.22 * span_x, cy), calibration_label, MM
        ):
            later.append(_Pending("calv", size=bs))
        if not _put_warp(placer, rec, up, size(3.5), u, wnear, piece_h):
            later.append(_Pending("warp", size=1.1 * bs, extra=up))
        put_anchored()  # they move more freely than the lines, so go after them here
        pending.append(_Pending("text", [head], 1.25 * bs, True, BLACK))
        if line:
            rec.comment(f"COLOURS {line}")
            swatches = [c for c, _w in tpage.colours() if c]
            pending.append(_Pending("colour", [line], 1.1 * bs, True, BLACK, swatches))
        for note in warn:
            pending.append(_Pending("text", [note], bs, False, RED))
        for note in notes:
            pending.append(_Pending("text", [note], bs, False, GREY))
        pending.append(_Pending("text", [title], 2.0 * bs, True, GREY))
        pending += later
    if pending:
        # One label block, hanging past the cut line as little as it can; the cut and sewn
        # lines then run on through it, over the white backing of its text.
        features = np.concatenate([np.zeros((0, 2, 2)), *placer._segments[n_frame:]], axis=0)
        band = _put_block(
            rec, placer, pending, outline, features, (cx, y1p), roll_width, MM, calibration_label
        )
        rec.polygon(cut_pts, stroke=BLACK, width=1.0)
        rec.polygon(sew_pts, stroke=GREY, width=0.6, dash=(3.0, 3.0))

    # 4. Repeated information and the legend: left out where they do not fit.
    info = [
        f"CUT {sheet.cut_count} - {sheet.fabric}" if sheet.cut_count else "MARK ONLY (cut 0)",
        " - ".join(f"{n} {v * MM:.0f}" for n, v in dimensions(sheet)) + " mm finished",
    ]
    inear = (cx, (tb[1] if tb else cy) - 2 * size(4))
    for text in info:
        ib = put(text, size(4), False, BLACK, inear, reach=0.25 * span_y)
        if ib is not None:
            inear = (cx, ib[1] - 1.5 * size(4))
    _put_legend(placer, rec, size(3), u, (cx - 0.25 * span_x, y1p - 0.3 * span_y), styled)

    fx0, fy0, fx1, fy1 = x0p, y0p, x1p, y1p
    if band is not None:
        fx0, fy0 = min(fx0, band[0]), min(fy0, band[1])
        fx1, fy1 = max(fx1, band[2]), max(fy1, band[3])
    return PieceArt(angle, outline, (fx0, fy0, fx1, fy1), band, rec)


def _put_anchored(
    placer: Placer,
    rec: Recorder,
    text: str,
    s: float,
    bold: bool,
    color: tuple[float, float, float],
    near: tuple[float, float],
    anchor: tuple[float, float],
    reach: float | None,
    symbol: str | None = None,
) -> Box | None:
    """Place a feature's label within ``reach`` of ``near``; a leader from ``anchor`` when
    the label is not beside it, never through another label. With a ``symbol`` (a
    marking's mark symbol, ADR-0074) it is drawn just before the text, in the box."""
    from envelopelab.export.templates import _symbol

    lead = 1.6 * s if symbol else 0.0
    w, h = lead + text_width(text, s, bold), line_height(s)
    c = placer.clearance
    refused: list[Box] = []
    try:
        for _attempt in range(8):
            at = placer.find(w, h, near, reach)
            if at is None:
                return None
            box: Box = (at[0], at[1], at[0] + w, at[1] + h)
            nx = min(max(anchor[0], box[0]), box[2])
            ny = min(max(anchor[1], box[1]), box[3])
            far = math.hypot(nx - anchor[0], ny - anchor[1]) > 3.0 * s
            leader = np.array([[[anchor[0], anchor[1]], [nx, ny]]])
            others = placer.boxes[: len(placer.boxes) - len(refused)]
            if far and any(
                segments_hit_box(leader, (b[0] - c, b[1] - c, b[2] + c, b[3] + c)).any()
                for b in others
            ):
                # Its leader would cross a label: take the spot out of play, look again.
                placer.add_box(box)
                refused.append(box)
                continue
            for _b in refused:
                placer.boxes.pop()
            refused = []
            placer.add_box(box)
            if symbol:
                _symbol(rec, symbol, box[0] + 0.6 * s, box[1] + 0.5 * h, 0.5 * s)
            rec.text(box[0] + lead, box[1] + TEXT_DESCENT * s, text, s, bold=bold, color=color)
            if far:
                rec.line(anchor[0], anchor[1], nx, ny, color=color, width=0.4)
                placer.add_lines(leader)
            return box
        return None
    finally:
        for _b in refused:
            placer.boxes.pop()


def _put_colours(
    placer: Placer,
    rec: Recorder,
    line: str,
    swatches: Sequence[str],
    s: float,
    near: tuple[float, float],
    span_x: float,
) -> Box | None:
    """The colour line with a swatch per colour before it (wrapped and shrunk to fit)."""
    from envelopelab.project.colours import colour_rgb

    while True:
        sw = 1.6 * s * len(swatches)
        for frac in (None, 0.8, 0.55):
            lines = [line] if frac is None else wrap(line, s, True, frac * span_x - sw)
            widths = [text_width(t, s, True) for t in lines]
            w = max(sw + widths[0], *widths[1:]) if len(widths) > 1 else sw + widths[0]
            pitch = 1.25 * s
            h = line_height(s) + pitch * (len(lines) - 1)
            at = placer.find(w, h, near)
            if at is None:
                continue
            x0, y0 = at
            box: Box = (x0, y0, x0 + w, y0 + h)
            placer.add_box(box)
            base = y0 + h - TEXT_ASCENT * s
            x = x0
            for swatch in swatches:
                rec.rect(x, base - 0.2 * s, 1.2 * s, 0.9 * s, fill=colour_rgb(swatch), stroke=BLACK)
                x += 1.6 * s
            for j, t in enumerate(lines):
                rec.text(x if j == 0 else x0, base - j * pitch, t, s, bold=True)
            return box
        if s <= MIN_TEXT_PT + 1e-9:
            return None
        s = max(MIN_TEXT_PT, 0.8 * s)


def _put_cal(
    placer: Placer,
    rec: Recorder,
    s: float,
    u: float,
    near: tuple[float, float],
    label_of: Callable[[float, float], str],
    mm: float,
) -> bool:
    """The calibration line across the page (longest that fits), its ticks and label."""
    from envelopelab.export.templates import calibration

    for length in CAL_LENGTHS:
        length, tick = calibration(length)
        label = label_of(length, tick)
        lw = length * PT_PER_M
        tw = text_width(label, s)
        w = max(lw, tw)
        th = 3 * u
        h = line_height(s) + 2.0 + th
        at = placer.find(w, h, near)
        if at is None:
            continue
        x0, y0 = at
        placer.add_box((x0, y0, x0 + w, y0 + h))
        _draw_cal(rec, x0, y0, length, tick, label, s, u, mm)
        return True
    return False


def _draw_cal(
    rec: Recorder,
    x0: float,
    y0: float,
    length: float,
    tick: float,
    label: str,
    s: float,
    u: float,
    mm: float,
) -> float:
    """Draw the across calibration line with its label under it, the block's lower-left
    at ``(x0, y0)``; returns the block's height, pt."""
    ly = y0 + line_height(s) + 2.0
    rec.comment(f"CAL {length * mm:.0f} {tick * mm:.0f}")
    rec.line(x0, ly, x0 + length * PT_PER_M, ly, width=1.0)
    for j in range(int(round(length / tick)) + 1):
        xt = x0 + j * tick * PT_PER_M
        rec.line(xt, ly, xt, ly + 3 * u, width=0.6)
    rec.text(x0, y0 + TEXT_DESCENT * s, label, s)
    return line_height(s) + 2.0 + 3 * u


def _put_calv(
    placer: Placer,
    rec: Recorder,
    s: float,
    u: float,
    near: tuple[float, float],
    label_of: Callable[[float, float], str],
    mm: float,
) -> bool:
    """The calibration line along the page (longest that fits), its ticks and label."""
    from envelopelab.export.templates import calibration

    for length in CAL_LENGTHS:
        length, tick = calibration(length)
        label = "along: " + label_of(length, tick)
        lh = length * PT_PER_M
        w = 3 * u + 3.0 + text_width(label, s)
        h = max(lh, line_height(s))
        at = placer.find(w, h, near)
        if at is None:
            continue
        x0, y0 = at
        placer.add_box((x0, y0, x0 + w, y0 + h))
        _draw_calv(rec, x0, y0, length, tick, label, s, u, mm)
        return True
    return False


def _draw_calv(
    rec: Recorder,
    x0: float,
    y0: float,
    length: float,
    tick: float,
    label: str,
    s: float,
    u: float,
    mm: float,
) -> None:
    rec.comment(f"CALV {length * mm:.0f} {tick * mm:.0f}")
    rec.line(x0, y0, x0, y0 + length * PT_PER_M, width=1.0)
    for j in range(int(round(length / tick)) + 1):
        yt = y0 + j * tick * PT_PER_M
        rec.line(x0, yt, x0 + 3 * u, yt, width=0.6)
    mid = y0 + length * PT_PER_M / 2
    rec.text(x0 + 3 * u + 3.0, mid - 0.25 * s, label, s)


def _warp_parts(
    up: FloatArray, length: float, s: float, u: float
) -> tuple[list[tuple[float, float, float, float]], tuple[float, float], Box]:
    """The warp arrow from the origin along ``up``: its strokes, the label's baseline start
    and the box of both, pt."""
    ux, uy = float(up[0]), float(up[1])
    n = math.hypot(ux, uy) or 1.0
    ux, uy = ux / n, uy / n
    ex, ey = ux * length, uy * length
    a, b = 5 * u, 3 * u
    strokes = [
        (0.0, 0.0, ex, ey),
        (ex, ey, ex - a * ux + b * uy, ey - a * uy - b * ux),
        (ex, ey, ex - a * ux - b * uy, ey - a * uy + b * ux),
    ]
    label = "UP / warp"
    lw = text_width(label, s)
    # The label just past the arrow's tip, on the side the arrow points to.
    gap = 3.0
    lx = ex + gap if ux >= 0 else ex - gap - lw
    ly = ey + gap if uy >= 0 else ey - gap - line_height(s)
    lx = lx if abs(ux) > 0.3 else ex - lw / 2
    xs = [0.0, ex, lx, lx + lw] + [q for st in strokes for q in (st[0], st[2])]
    ys = [0.0, ey, ly, ly + line_height(s)] + [q for st in strokes for q in (st[1], st[3])]
    base = (lx, ly + TEXT_DESCENT * s)
    return strokes, base, (min(xs), min(ys), max(xs), max(ys))


def _put_warp(
    placer: Placer,
    rec: Recorder,
    up: FloatArray,
    s: float,
    u: float,
    near: tuple[float, float],
    piece_h: float,
) -> bool:
    """The UP / warp arrow, as long as fits (20 % of the piece's height down to 30 mm)."""
    for frac in (0.2, 0.12, 0.07):
        length = max(frac * piece_h, 0.03 * PT_PER_M)
        strokes, base, box = _warp_parts(up, length, s, u)
        w, h = box[2] - box[0], box[3] - box[1]
        at = placer.find(w, h, near)
        if at is None:
            continue
        dx, dy = at[0] - box[0], at[1] - box[1]
        placer.add_box((at[0], at[1], at[0] + w, at[1] + h))
        for x0, y0, x1, y1 in strokes:
            rec.line(x0 + dx, y0 + dy, x1 + dx, y1 + dy, width=1.0)
        rec.text(base[0] + dx, base[1] + dy, "UP / warp", s)
        return True
    return False


def _legend(
    styled: Sequence[Any],
) -> list[tuple[str, tuple[float, float, float], Sequence[float] | None, float, str | None]]:
    """The legend of a page: every line on it by its pattern, so it reads in black and
    white (ADR-0074): text, colour, dash, width and key (a mark symbol, ``"ticks"`` or
    None)."""
    from envelopelab.export.templates import FEATURE_STYLES, SEW_DASH, TRIM_DASH

    out: list[tuple[str, tuple[float, float, float], Sequence[float] | None, float, str | None]]
    out = [
        ("CUT LINE (solid) - cut here", BLACK, None, 1.0, None),
        ("SEW LINE (dotted) - finished outline", GREY, SEW_DASH, 0.7, None),
    ]
    for k, ov in enumerate(styled):
        dash, symbol = FEATURE_STYLES[k % len(FEATURE_STYLES)]
        what = ov.label.upper() if ov.label else "MARKS"
        out.append((f"{what} - its line and numbered marks", RED, dash, 1.1, symbol))
    if any(ov.hole_cuts or ov.holes for ov in styled):
        out.append(
            ("FEED HOLE - solid circle: cut; patterned: finished edge", BLACK, None, 0.8, None)
        )
    if any(ov.trims for ov in styled):
        out.append(("TRIM LINE (heavy dash-dot) - trim to here", BLACK, TRIM_DASH, 1.6, None))
    out.append(("DIMENSION (end ticks) - finished size, mm", BLUE, None, 0.8, "ticks"))
    return out


def _put_legend(
    placer: Placer,
    rec: Recorder,
    s: float,
    u: float,
    near: tuple[float, float],
    styled: Sequence[Any],
) -> bool:
    """The line legend (left out when it does not fit)."""
    from envelopelab.export.templates import _symbol

    legend = _legend(styled)
    sample = 14 * u
    pitch = 1.35 * s
    w = sample + 2 * u + max(text_width(t, s) for t, *_rest in legend)
    h = line_height(s) + pitch * (len(legend) - 1)
    at = placer.find(w, h, near)
    if at is None:
        return False
    x0, y0 = at
    placer.add_box((x0, y0, x0 + w, y0 + h))
    top = y0 + h - TEXT_ASCENT * s
    for j, (text, colour, dash, width, key) in enumerate(legend):
        y = top - j * pitch
        a, b = (x0, y + 0.3 * s), (x0 + sample, y + 0.3 * s)
        rec.polygon([a, b], stroke=colour, width=width, dash=dash, closed=False)
        if key == "ticks":
            for x in (a[0], b[0]):
                rec.line(x, a[1] - 0.3 * s, x, a[1] + 0.3 * s, color=colour, width=0.8)
        elif key is not None:
            _symbol(rec, key, x0 + sample / 2, a[1], 0.35 * s)
        rec.text(x0 + sample + 2 * u, y, text, s, color=BLACK if colour == RED else colour)
    return True


#: Widths tried for a label block, m (the narrowest whose spot costs least is used;
#: source: assumed).
BLOCK_WIDTHS = (0.10, 0.15, 0.22, 0.30)
#: Space between items in a label block, pt (source: assumed).
BLOCK_GAP = 4.0


def _put_block(
    rec: Recorder,
    placer: Placer,
    pending: Sequence[_Pending],
    outline: FloatArray,
    features: FloatArray,
    near: tuple[float, float],
    roll_width: float,
    mm: float,
    label_of: Callable[[float, float], str],
) -> Box:
    """Pack ``pending`` into the smallest label block that suits the piece and place it
    hanging as little as it can past the cut outline (ADR-0084); returns its box
    (recorded as ``%LABELS x0 y0 x1 y1`` once moved onto a page). Every line of text in
    it has a white backing; the caller draws the cut and sewn lines over it again."""
    from envelopelab.export.page_layout import straddle_spot
    from envelopelab.export.templates import MARGIN

    widest = max(0.10, roll_width - 2 * MARGIN)
    best: tuple[float, float, float, list[tuple[float, float, _Item]], float, float] | None
    best = None
    for w_m in BLOCK_WIDTHS:
        if w_m > widest + 1e-9:
            break
        width = w_m * PT_PER_M
        items = _block_items(pending, width, mm, label_of)
        spots, bw, bh = _shelves(items, width)
        x, y, cost = straddle_spot(outline, bw, bh, placer.boxes, features, near)
        if best is None or cost < best[2] - 1e-6:
            best = (x, y, cost, spots, bw, bh)
    assert best is not None
    x0, y0, _cost, spots, bw, bh = best
    sub = Recorder()
    for dx, dy_top, item in spots:
        item.draw(sub, x0 + dx, y0 + bh - dy_top)
    for op in sub.ops:
        if op[0] == "text":
            tx, ty, text, size = op[1]
            bold = bool(op[2].get("bold", False))
            rec.rect(
                tx - 1.0,
                ty - TEXT_DESCENT * size - 1.0,
                text_width(text, size, bold) + 2.0,
                (TEXT_ASCENT + TEXT_DESCENT) * size + 2.0,
                fill=(1.0, 1.0, 1.0),
            )
        rec.ops.append(op)
    box: Box = (x0, y0, x0 + bw, y0 + bh)
    placer.add_box(box)
    return box


@dataclass
class _Item:
    """One item of a label block: its size (pt) and how to draw it with its top-left
    corner at a point."""

    width: float
    height: float
    draw: Callable[[Recorder, float, float], None]
    #: A row of its own (text); drawings (calibration lines, arrow) share rows.
    solo: bool = False


def _shelves(
    items: Sequence[_Item], width: float
) -> tuple[list[tuple[float, float, _Item]], float, float]:
    """Lay ``items`` in rows no wider than ``width`` (pt), left to right: each item's
    offset from the block's top-left corner (right, down) and the block's size, pt."""
    out: list[tuple[float, float, _Item]] = []
    x = top = row_h = used = 0.0
    for item in items:
        if x > 0.0 and (item.solo or out[-1][2].solo or x + item.width > width):
            top += row_h + BLOCK_GAP
            x = row_h = 0.0
        out.append((x, top, item))
        used = max(used, x + item.width)
        x += item.width + 2 * BLOCK_GAP
        row_h = max(row_h, item.height)
    return out, used, top + row_h


def _block_items(
    pending: Sequence[_Pending],
    width: float,
    mm: float,
    label_of: Callable[[float, float], str],
) -> list[_Item]:
    """The items of a label block ``width`` pt wide, at their own sizes."""
    from envelopelab.export.templates import calibration
    from envelopelab.project.colours import colour_rgb

    u = 1.0  # tick and arrow scale of a block: the smallest drawn
    out: list[_Item] = []
    for item in pending:
        s = item.size
        if item.kind in ("text", "colour"):
            swatches = list(item.extra or []) if item.kind == "colour" else []
            sw = 1.6 * s * len(swatches)
            lines: list[str] = []
            for text in item.lines:
                lines += wrap(text, s, item.bold, width - sw)
            pitch = 1.25 * s
            h = line_height(s) + pitch * (len(lines) - 1)
            w = max(
                text_width(t, s, item.bold) + (sw if j == 0 else 0.0) for j, t in enumerate(lines)
            )

            def draw(
                r: Recorder,
                x: float,
                top: float,
                lines: list[str] = lines,
                item: _Pending = item,
                s: float = s,
                sw: float = sw,
                pitch: float = pitch,
                swatches: list[str] = swatches,
            ) -> None:
                base = top - TEXT_ASCENT * s
                xs = x
                for swatch in swatches:
                    r.rect(
                        xs, base - 0.2 * s, 1.2 * s, 0.9 * s, fill=colour_rgb(swatch), stroke=BLACK
                    )
                    xs += 1.6 * s
                for j, t in enumerate(lines):
                    r.text(
                        x + (sw if j == 0 else 0.0),
                        base - j * pitch,
                        t,
                        s,
                        bold=item.bold,
                        color=item.color,
                    )

            out.append(_Item(w, h, draw, solo=True))
        elif item.kind == "cal":
            length = max((v for v in CAL_LENGTHS if v * PT_PER_M <= width), default=0.1)
            length, tick = calibration(length)
            label = label_of(length, tick)
            h = line_height(s) + 2.0 + 3 * u
            w = max(length * PT_PER_M, text_width(label, s))

            def draw_cal(
                r: Recorder,
                x: float,
                top: float,
                length: float = length,
                tick: float = tick,
                label: str = label,
                s: float = s,
                h: float = h,
            ) -> None:
                _draw_cal(r, x, top - h, length, tick, label, s, u, mm)

            out.append(_Item(w, h, draw_cal))
        elif item.kind == "calv":
            length, tick = calibration(0.1)
            label = "along: " + label_of(length, tick)
            h = length * PT_PER_M
            w = 3 * u + 3.0 + text_width(label, s)

            def draw_calv(
                r: Recorder,
                x: float,
                top: float,
                length: float = length,
                tick: float = tick,
                label: str = label,
                s: float = s,
                h: float = h,
            ) -> None:
                _draw_calv(r, x, top - h, length, tick, label, s, u, mm)

            out.append(_Item(w, h, draw_calv))
        elif item.kind == "warp":
            strokes, base, box = _warp_parts(item.extra, 0.05 * PT_PER_M, s, u)

            def draw_warp(
                r: Recorder,
                x: float,
                top: float,
                strokes: Any = strokes,
                base: Any = base,
                box: Box = box,
                s: float = s,
            ) -> None:
                dx, dy = x - box[0], top - box[3]
                for a0, b0, a1, b1 in strokes:
                    r.line(a0 + dx, b0 + dy, a1 + dx, b1 + dy, width=1.0)
                r.text(base[0] + dx, base[1] + dy, "UP / warp", s)

            out.append(_Item(box[2] - box[0], box[3] - box[1], draw_warp))
    return out
