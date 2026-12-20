"""1:1 pattern templates of a build pack (PDF): one file per piece, one page per file.

Every piece to cut gets its own PDF, as a builder cuts them (ADR-0038):

* ``<slug>-panel-<R>.pdf``: envelope row ``R``, clean (cut once per gore);
* ``<slug>-panel-<R>-gore-<g>.pdf``: the panel ``R`` of gore ``g`` when a special shape
  is sewn on it or a feed hole is cut in it: the same panel with that panel's footprint
  lines, side ticks, numbered match marks and feed holes drawn on (every shape's marks
  on that panel), to mark one cut panel before assembly;
* ``<slug>-parachute-panel.pdf``, ``<slug>-parachute-centre.pdf``: the parachute pieces;
* ``<slug>-<shape>-<piece>.pdf``: every skin piece of every special shape;
* ``<slug>-<overlay>-overlay.pdf``: every overlay (appliqué, ADR-0056), cut once.

The page is exactly the piece at 1:1 plus a 20 mm margin, so the **whole piece is always
on one page**, never split. Pages are drawn in the print roll's frame (pack format 4,
ADR-0042): the **page width runs across the roll** and is never wider than it, the
**page height runs along the roll** and may be any length, so a page prints at 100 %
without being rotated. The piece is turned on the page to fit (:func:`roll_fit`): a
quarter turn first, the row height across the roll as panels are cut across the bolt,
then upright, then the narrowest turn of a piece that fits no other way. A piece wider
than the roll at any turn stays whole and its page says so in red (join paper or plot it
in parts). The bottom margin of every page says how it goes on the roll: an arrow across
the page with its width and the roll's, and the piece's turn; the UP / warp arrow turns
with the piece, so the template is laid on the cloth by its grain, not by the page.

A page shows the cut outline (solid), the sewn outline (dotted), feature marks in red
(footprint lines, match marks, feed holes, side ticks), the finished widths and height in
blue, the panel letter, cut count, fabric and finished size, the panel colours when the
design has them (a swatch per colour and which gores or pieces to cut in each, ADR-0055;
preceded by a ``%COLOURS <line>`` comment), the warp (UP) arrow, a legend, and two
calibration lines, across and along the page. Their labels are generated
from the lengths that draw them; each line is preceded by a ``%CAL L T`` or ``%CALV L T``
comment in the page stream so that :mod:`envelopelab.export.qa` can measure it, and each
page by ``%PAGE <sheet> 1 1 <turn> <marking sheets drawn over it>``.

With nesting on (ADR-0062) the pack also has ``<slug>-nested-roll.pdf``: every template
page's piece once more, nested several to a page across the full roll width
(:mod:`envelopelab.export.nesting`, :func:`write_nested_pdf`), so fewer sheets need
printing. A piece that cannot share a sheet is printed from its own template only.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from envelopelab.solvers.membrane import FloatArray

if TYPE_CHECKING:
    from envelopelab.export.build_pack import Sheet
    from envelopelab.export.nesting import NestLayout, NestSettings
    from envelopelab.features.primitives import DesignCheck

PT_PER_M = 72.0 / 0.0254
MARGIN = 0.02  # m round the cut outline (the header, legend and scales sit inside the piece)
CAL_LENGTHS = (0.5, 0.3, 0.2, 0.1)  # m, the longest that fits is drawn
BLACK = (0.0, 0.0, 0.0)
GREY = (0.35, 0.38, 0.42)
RED = (0.8, 0.1, 0.1)
BLUE = (0.11, 0.37, 0.71)


def piece_name(name: str) -> str:
    """A sheet name as it appears in a file name (letters kept as they are: ``eye-G1``)."""
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") or "piece"


def slug(name: str) -> str:
    """A file-name prefix from a design name (lower case, words joined by hyphens)."""
    text = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return text or "design"


@dataclass
class Overlay:
    """Markings of one gore drawn over a shared panel (a marking sheet, relabelled)."""

    label: str
    lines: list[FloatArray] = field(default_factory=list)
    holes: list[tuple[float, float, float]] = field(default_factory=list)
    hole_cuts: list[tuple[float, float, float]] = field(default_factory=list)
    marks: list[tuple[float, float, str]] = field(default_factory=list)
    ticks: list[FloatArray] = field(default_factory=list)
    source: str = ""  # the marking sheet drawn


@dataclass
class TemplatePage:
    """One piece on its page: the sheet, its big title and the markings drawn over it."""

    sheet: Sheet
    title: str
    overlays: list[Overlay] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: The gore of a page drawn for one panel of a row (its marking page; None: every
    #: gore's): the page shows that panel's colour only.
    gore: int | None = None

    def colours(self) -> list[tuple[str | None, list[int]]]:
        """The panel colours on this page (ADR-0055): the sheet's, or only this gore's."""
        if self.gore is None:
            return list(self.sheet.colours)
        return [(c, [self.gore]) for c, where in self.sheet.colours if self.gore in where]

    def colour_line(self) -> str:
        """The page's panel colours in words (``""``: none)."""
        from envelopelab.export.build_pack import colour_line

        colours = self.colours()
        if self.gore is not None and colours:
            colour = colours[0][0]
            return f"colour of this panel (gore {self.gore}): {colour or 'none chosen'}"
        return colour_line(colours, self.sheet.kind)


@dataclass
class TemplateFile:
    """One template PDF: its file name, a one-line description and its pages."""

    name: str
    description: str
    pages: list[TemplatePage]


def _letter(sheet: Sheet) -> str:
    return sheet.piece.removeprefix("row ").strip()


def _overlay(marking: Sheet) -> Overlay:
    label = marking.piece  # "gore 3 row D"
    gore = label.split(" row ")[0].upper()
    shape = marking.name.split("-mark-")[0]
    return Overlay(
        f"{shape} - {gore}",
        list(marking.lines),
        list(marking.holes),
        list(marking.hole_cuts),
        list(marking.marks),
        list(marking.ticks),
        marking.name,
    )


def template_files(name: str, sheets: Sequence[Sheet]) -> list[TemplateFile]:
    """The template files of a pack (module docstring), in reading order.

    Parameters
    ----------
    name : str
        Design name (for the file-name prefix, :func:`slug`).
    sheets : sequence of Sheet
        Every sheet of the pack (envelope rows, marking sheets, parachute, skin pieces).
    """
    from envelopelab.export.build_pack import row_pieces_of, row_sheets

    stem = slug(name)
    rows = row_sheets(sheets)
    markings: dict[str, list[Sheet]] = {}
    for s in sheets:
        if s.kind == "marking":
            markings.setdefault(s.name.rsplit("-", 1)[1], []).append(s)
    files: list[TemplateFile] = []

    # Marking sheets by envelope panel: (row letter, gore) -> every shape's marks there.
    by_panel: dict[tuple[str, int], list[Sheet]] = {}
    for m in (m for ms in markings.values() for m in ms):
        gore = int(m.piece.split()[1])
        by_panel.setdefault((m.name.rsplit("-", 1)[1], gore), []).append(m)

    for row in rows:
        letter = _letter(row)
        pieces = row_pieces_of(sheets, row)
        halved = pieces != [row]
        if not halved:
            files.append(
                TemplateFile(
                    f"{stem}-panel-{letter}.pdf",
                    f"panel {letter}, cut {row.cut_count}",
                    [TemplatePage(row, f"PANEL {letter}")],
                )
            )
        for half in pieces if halved else []:
            side = half.name.rsplit("-", 2)[-2]  # envelope-row-C-left-half
            files.append(
                TemplateFile(
                    f"{stem}-panel-{letter}-{side}-half.pdf",
                    f"panel {letter} {side} half (half gore), cut {half.cut_count}",
                    [TemplatePage(half, f"PANEL {letter} - {side.upper()} HALF")],
                )
            )
        for gore in sorted(g for (r, g) in by_panel if r == letter):
            marks = by_panel[(letter, gore)]
            shapes = sorted({m.name.split("-mark-")[0] for m in marks})
            notes = [
                f"MARK ONLY: one of the {row.cut_count} panels {letter} - the one for gore "
                f"{gore}; mark it before the envelope is assembled"
                + ("; sew its two halves together first" if halved else "")
            ]
            for m in marks:
                notes += [n for n in m.notes if n not in notes]
            files.append(
                TemplateFile(
                    f"{stem}-panel-{letter}-gore-{gore}.pdf",
                    f"panel {letter} of gore {gore}, marked for {', '.join(shapes)}",
                    [
                        TemplatePage(
                            row,
                            f"PANEL {letter} - GORE {gore}",
                            [_overlay(m) for m in marks],
                            notes,
                            gore,
                        )
                    ],
                )
            )
    for s in sheets:
        if s.kind == "parachute panel":
            files.append(
                TemplateFile(
                    f"{stem}-{piece_name(s.name)}.pdf",
                    f"{s.piece}, cut {s.cut_count}",
                    [TemplatePage(s, s.piece.upper())],
                )
            )
    for s in sheets:
        if s.kind == "overlay":
            files.append(
                TemplateFile(
                    f"{stem}-{piece_name(s.name)}.pdf",
                    f"{s.piece} (appliqué), cut {s.cut_count}",
                    [TemplatePage(s, s.piece.upper())],
                )
            )
    for s in sheets:
        if s.kind == "skin piece":
            shape = s.name.rsplit("-", 1)[0]
            files.append(
                TemplateFile(
                    f"{stem}-{piece_name(s.name)}.pdf",
                    f"special shape {shape}: skin piece {s.piece}, cut {s.cut_count}",
                    [TemplatePage(s, s.piece.upper())],
                )
            )
    return files


def shape_piece_files(name: str, sheets: Sequence[Sheet], shape: str) -> list[str]:
    """The template files of a special shape's skin pieces, in order."""
    stem = slug(name)
    return [
        f"{stem}-{piece_name(s.name)}.pdf"
        for s in sheets
        if s.kind == "skin piece" and s.name.rsplit("-", 1)[0] == shape
    ]


def calibration(length_available: float) -> tuple[float, float]:
    """The calibration line that fits in ``length_available`` (m): length and tick, m."""
    from envelopelab.export.build_pack import CALIBRATION_TICK

    for length in CAL_LENGTHS:
        if length <= length_available:
            return length, CALIBRATION_TICK if length >= 0.2 else 0.05
    return CAL_LENGTHS[-1], 0.05


#: Turns tried first, in order (deg, counter-clockwise on the page): the row height across
#: the roll, as panels are cut across the bolt (the shop pack's rule), then upright.
PREFERRED_TURNS = (90.0, 0.0)


def turn_points(points: FloatArray, angle: float) -> FloatArray:
    """``points`` (m) turned ``angle`` degrees counter-clockwise about the origin."""
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    pts = np.asarray(points, dtype=np.float64)
    out: FloatArray = np.column_stack(
        [c * pts[:, 0] - s * pts[:, 1], s * pts[:, 0] + c * pts[:, 1]]
    )
    return out


@dataclass(frozen=True)
class RollFit:
    """How a piece's 1:1 page lies on the print roll.

    The page is drawn in the roll's frame: its **width runs across the roll** (it must not
    be wider than the roll) and its **height along the roll** (any length). The page is
    the cut outline, turned ``angle`` degrees, plus :data:`MARGIN` all round.

    Attributes
    ----------
    angle : float
        Turn of the piece on the page, deg counter-clockwise: 90 puts the piece's height
        (its UP / warp arrow) across the roll, 0 is upright, anything else the narrowest
        turn of a piece that fits no other way.
    across : float
        Page width, across the roll, m.
    along : float
        Page height, along the roll, m.
    roll_width : float
        Roll width, m.
    """

    angle: float
    across: float
    along: float
    roll_width: float

    @property
    def fits(self) -> bool:
        """True when the page is no wider than the roll."""
        return self.across <= self.roll_width

    @property
    def oversize(self) -> bool:
        """True when the piece is wider than the roll however it is turned."""
        return not self.fits

    @property
    def short_side(self) -> float:
        """The page's width across the roll, m (the narrowest found)."""
        return self.across

    def describe(self) -> str:
        """How the piece is printed, in words (e.g. ``turned 90° (its height across the
        roll)``)."""
        if self.angle == 90.0:
            return "turned 90° (its height across the roll)"
        if self.angle == 0.0:
            return "upright (its width across the roll)"
        return f"turned {self.angle:.1f}°"


#: Recent :func:`roll_fit` results by (outline bytes, roll width): the same outlines are
#: fitted again on every refresh of the views and checks, and the fit of a dense outline
#: costs milliseconds (a pure function, so a cached result is the same result).
_ROLL_FITS: dict[tuple[bytes, tuple[int, ...], float], RollFit] = {}
_ROLL_FITS_MAX = 512


def roll_fit(cut: FloatArray, roll_width: float) -> RollFit:
    """How the 1:1 page of a piece with cut outline ``cut`` lies on the roll (cached by
    outline and roll width, :func:`_roll_fit`)."""
    pts = np.ascontiguousarray(cut, dtype=np.float64)
    key = (pts.tobytes(), pts.shape, float(roll_width))
    hit = _ROLL_FITS.get(key)
    if hit is None:
        if len(_ROLL_FITS) >= _ROLL_FITS_MAX:
            _ROLL_FITS.pop(next(iter(_ROLL_FITS)))  # the oldest
        hit = _ROLL_FITS[key] = _roll_fit(pts, roll_width)
    return hit


def _roll_fit(cut: FloatArray, roll_width: float) -> RollFit:
    """How the 1:1 page of a piece with cut outline ``cut`` lies on the roll.

    The turns of :data:`PREFERRED_TURNS` are tried in order and the first whose page is
    no wider than the roll is taken. Otherwise the piece is turned to its narrowest: the
    width of a convex outline is least across one of its hull edges (rotating calipers,
    [Toussaint]), so every hull edge is laid along the roll in turn and the narrowest
    page kept; when even that is wider than the roll the piece is oversize.

    Parameters
    ----------
    cut : ndarray, shape (n, 2)
        Cut outline of the piece, m.
    roll_width : float
        Width of the roll the page is printed on, m.

    Returns
    -------
    RollFit
        Turn (deg) and page size across and along the roll (m).

    References
    ----------
    .. [Toussaint] G. T. Toussaint, "Solving geometric problems with the rotating
       calipers", Proc. IEEE MELECON '83 (1983).
    """
    pts = np.asarray(cut, dtype=np.float64)

    def page(angle: float) -> RollFit:
        span = np.ptp(turn_points(pts, angle), axis=0)
        return RollFit(
            angle, float(span[0]) + 2 * MARGIN, float(span[1]) + 2 * MARGIN, float(roll_width)
        )

    for angle in PREFERRED_TURNS:
        fit = page(angle)
        if fit.fits:
            return fit
    from scipy.spatial import ConvexHull

    hull = pts[ConvexHull(pts).vertices]
    edges = np.roll(hull, -1, axis=0) - hull
    # Turn each edge to run up the page (along the roll); angles in (-90, 90].
    turns = np.round(90.0 - np.mod(np.degrees(np.arctan2(edges[:, 1], edges[:, 0])), 180.0), 3)
    # The width across each edge (exact, O(H log H)) shortlists the edges; the page width
    # of the rounded turn is then measured on those only, so the turn chosen is the one
    # measuring every turn's page would choose.
    width = _edge_widths(hull, edges)
    near = np.flatnonzero(width <= float(width.min()) + WIDTH_SHORTLIST)
    a = np.radians(turns[near])
    across = np.ptp(np.cos(a)[:, None] * hull[:, 0] - np.sin(a)[:, None] * hull[:, 1], axis=1)
    return page(float(turns[int(near[int(np.argmin(across))])]))


#: Edges whose exact width is within this of the least are measured at their rounded
#: turn (:func:`_roll_fit`), m: well above the width change of rounding a turn to
#: 0.001 deg on a piece of up to 10 m (1.7e-4 m).
WIDTH_SHORTLIST = 1e-3


def _edge_widths(hull: FloatArray, edges: FloatArray) -> FloatArray:
    r"""Width of a convex polygon across each of its edges, m (rotating calipers).

    For the counter-clockwise ``hull`` the outward normals' angles increase round the
    polygon, so the vertex farthest from edge :math:`k` (the support point in the
    direction of its inward normal) is found by a binary search on those angles; the
    width is that vertex's distance from the edge's line.
    """
    length = np.hypot(edges[:, 0], edges[:, 1])
    normal = np.column_stack([edges[:, 1], -edges[:, 0]]) / length[:, None]
    ang = np.unwrap(np.arctan2(normal[:, 1], normal[:, 0]))
    start = float(ang[0])
    # Direction of the inward normal, brought into [start, start + 2 pi).
    want = np.mod(ang + math.pi - start, 2.0 * math.pi) + start
    # Vertex j lies between edge j - 1 and edge j: the support point of a direction
    # between their normals.
    j = np.searchsorted(ang, want) % len(hull)
    out: FloatArray = np.einsum("ij,ij->i", hull - hull[j], normal)
    return out


@dataclass(frozen=True)
class PageLayout:
    """How a sheet sits on its page, in the roll's frame (:class:`RollFit`): the turn
    (deg), the page width across the roll and height along it (m), and the lower-left
    corner (m) of the turned cut outline, :data:`MARGIN` inside the page's corner."""

    angle: float
    width: float
    height: float
    origin: tuple[float, float]

    def to_page(self, x: float, y: float) -> tuple[float, float]:
        """Page coordinates (pt) of the sheet point ``(x, y)`` (m)."""
        ((px, py),) = turn_points(np.array([[x, y]]), self.angle)
        return (
            (float(px) - self.origin[0] + MARGIN) * PT_PER_M,
            (float(py) - self.origin[1] + MARGIN) * PT_PER_M,
        )


def layout(sheet: Sheet, roll_width: float) -> PageLayout:
    """The page of ``sheet`` on a roll ``roll_width`` m wide (:func:`roll_fit`): always
    the whole piece on one page, the page's width across the roll and height along it."""
    fit = roll_fit(sheet.cut, roll_width)
    lo = turn_points(sheet.cut, fit.angle).min(axis=0)
    return PageLayout(fit.angle, fit.across, fit.along, (float(lo[0]), float(lo[1])))


def oversize(sheet: Sheet, roll_width: float) -> bool:
    """True when a piece is wider than the roll however it is turned (it cannot be
    printed on one width of the roll; its page says so)."""
    return roll_fit(sheet.cut, roll_width).oversize


def roll_checks(pieces: Sequence[tuple[str, FloatArray]], roll_width: float) -> list[DesignCheck]:
    """Check that every piece's 1:1 page fits the roll (:func:`roll_fit`).

    A piece whose page is wider than the roll however it is turned cannot be printed on
    one width of the roll: it gets a *warning* of its own (paper must be joined, or the
    piece split with more panels or a horizontal split). When every piece fits, one
    informative check gives the widest page across the roll.

    Parameters
    ----------
    pieces : sequence of (str, ndarray)
        Label and cut outline (m) of each piece, as drawn on its page.
    roll_width : float
        Roll width, m.

    Returns
    -------
    list of DesignCheck
        Named ``roll width``; value and limit in m (the page's width across the roll and
        the roll).
    """
    from envelopelab.features.primitives import DesignCheck

    out: list[DesignCheck] = []
    widest = 0.0
    for label, cut in pieces:
        fit = roll_fit(cut, roll_width)
        widest = max(widest, fit.short_side)
        if fit.oversize:
            out.append(
                DesignCheck(
                    "roll width",
                    fit.short_side,
                    roll_width,
                    "m",
                    "warning",
                    f"piece {label} is {fit.across * 1000:.0f} mm across the roll at its "
                    f"narrowest ({fit.describe()}): LARGER THAN THE {roll_width * 1000:.0f} mm "
                    "ROLL AT ANY TURN; join paper, or split the piece (more panels or a "
                    "horizontal split)",
                )
            )
    if pieces and not out:
        out.append(
            DesignCheck(
                "roll width",
                widest,
                roll_width,
                "m",
                "info",
                f"every piece's page fits the {roll_width * 1000:.0f} mm roll (widest "
                f"{widest * 1000:.0f} mm across it)",
            )
        )
    return out


def _edge_length(points: FloatArray) -> float:
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


def dimensions(sheet: Sheet) -> list[tuple[str, float]]:
    """Finished dimensions drawn on a page: bottom and top widths and height, m."""
    out: list[tuple[str, float]] = []
    for edge in ("bottom", "top"):
        if edge in sheet.edges and len(sheet.edges[edge]) > 1:
            out.append((edge, _edge_length(sheet.edges[edge])))
    out.append(("height", sheet.finished_size[1]))
    return out


def dimension_lines(sheet: Sheet) -> list[tuple[str, float, FloatArray]]:
    """The blue finished-dimension lines drawn on a page: name, value (m) and the line's
    two ends in the sheet's coordinates (m). Skin pieces and overlays have none.

    Every line lies inside the sewn outline, so no label is drawn outside the piece: a
    bottom or top line runs 40 mm in from its edge, cut to the outline there; the height
    line runs up the piece where every height is inside it (towards the right; left out
    when no single vertical line is, e.g. a crescent).
    """
    from envelopelab.export.page_layout import interior

    if sheet.kind in ("skin piece", "overlay"):
        return []
    fin = np.asarray(sheet.finished, dtype=np.float64)
    lo, hi = fin.min(axis=0), fin.max(axis=0)
    out: list[tuple[str, float, FloatArray]] = []
    end = 0.02  # m kept clear of the outline at each end
    for name, value in dimensions(sheet):
        if name in sheet.edges:
            e = sheet.edges[name]
            y = float(np.mean([e[0][1], e[-1][1]])) + (-0.04 if name == "top" else 0.04)
            a, b = sorted((float(e[0][0]), float(e[-1][0])))
            mid = (a + b) / 2
            spans = [sp for sp in interior(fin, y) if sp[0] <= mid <= sp[1]]
            if not spans:
                continue
            a, b = max(a, spans[0][0] + end), min(b, spans[0][1] - end)
            if b - a < 0.05:
                continue
            out.append((name, value, np.array([[a, y], [b, y]], dtype=float)))
        else:
            ys = np.linspace(float(lo[1]), float(hi[1]), 81)[1:-1]
            ys = np.concatenate([ys, fin[(fin[:, 1] > lo[1]) & (fin[:, 1] < hi[1]), 1]])
            left, right = -np.inf, np.inf
            for y in ys:
                spans = interior(fin, float(y))
                if len(spans) != 1:
                    left, right = np.inf, -np.inf
                    break
                left, right = max(left, spans[0][0]), min(right, spans[0][1])
            if right - left < 2 * end:
                continue
            x = max(min(float(hi[0]) - 0.06, right - end), left + end)
            out.append((name, value, np.array([[x, lo[1] + end], [x, hi[1] - end]], dtype=float)))
    return out


#: Smallest bottom margin of a page, holding its footer, m.
FOOTER_SIZE = 9.0  # pt, the footer's text size (shrunk to MIN_TEXT_PT on a narrow page)


def _footer_lines(text: str, width: float) -> tuple[list[str], float]:
    """The footer ``text`` wrapped to ``width`` pt: its lines and size (pt)."""
    from envelopelab.export.page_layout import MIN_TEXT_PT, wrap

    size = FOOTER_SIZE
    lines = wrap(text, size, False, width)
    while len(lines) > 2 and size > MIN_TEXT_PT:
        size = max(MIN_TEXT_PT, size - 0.5)
        lines = wrap(text, size, False, width)
    return lines, size


def _footer_height(lines: Sequence[str], size: float) -> float:
    """Height of the page's bottom margin for a footer of ``lines``, pt (at least
    :data:`MARGIN`): the arrow, the lines and a little space."""
    return max(MARGIN * PT_PER_M, 6.0 + 9.0 + 1.25 * size * len(lines) + 4.0)


def _draw_footer(
    canvas: object, width: float, lines: Sequence[str], size: float, color: tuple[float, ...]
) -> None:
    """A double arrow across the page above its bottom edge and the footer's lines over
    it (preceded by ``%FOOTER``)."""
    from envelopelab.report.pdf import PdfCanvas

    assert isinstance(canvas, PdfCanvas)
    canvas.comment("FOOTER")
    s = 9.0
    y = 6.0 + 0.5 * s
    rgb = (float(color[0]), float(color[1]), float(color[2]))
    canvas.line(4.0, y, width - 4.0, y, color=rgb, width=0.8)
    for x, d in ((4.0, 1.0), (width - 4.0, -1.0)):
        canvas.line(x, y, x + d * s, y + 0.5 * s, color=rgb, width=0.8)
        canvas.line(x, y, x + d * s, y - 0.5 * s, color=rgb, width=0.8)
    base = y + 0.5 * s + 4.0 + 0.21 * size
    for j, text in enumerate(reversed(list(lines))):
        canvas.text(2.0 * s, base + j * 1.25 * size, text, size=size, color=rgb)


def page_size(tpage: TemplatePage, roll_width: float) -> tuple[float, float]:
    """Size of a piece's own template page, m: across the roll and along it."""
    from envelopelab.export.piece_art import piece_art

    fit = roll_fit(tpage.sheet.cut, roll_width)
    art = piece_art(tpage, fit.angle, roll_width)
    fx0, fy0, fx1, fy1 = art.frame
    width = fx1 - fx0 + 2 * MARGIN * PT_PER_M
    lines, size = _footer_lines(_roll_text(fit.angle, width, roll_width), width - 18.0)
    height = fy1 - fy0 + MARGIN * PT_PER_M + _footer_height(lines, size)
    return width / PT_PER_M, height / PT_PER_M


def _roll_text(angle: float, width: float, roll: float) -> str:
    """The footer of a piece's own page: how it goes on the roll (``width`` in pt)."""
    across = width / PT_PER_M * 1000
    turn = "upright" if angle == 0.0 else f"piece turned {angle:g} deg"
    if across <= roll * 1000 + 1e-6:
        return (
            f"ACROSS THE ROLL: {across:.0f} mm of the {roll * 1000:.0f} mm roll - {turn} - "
            "print at 100 %, page width across the roll, do not rotate"
        )
    return (
        f"LARGER THAN THE {roll * 1000:.0f} MM ROLL AT ANY TURN: {across:.0f} mm across at its "
        "narrowest - join paper, or plot this sheet in parts"
    )


def write_template_pdf(
    tfile: TemplateFile, path: str | Path, roll_width: float
) -> list[dict[str, object]]:
    """Write one template file; returns a record of every page written (sheet, band,
    bands, turn, size, where the piece is on the page, markings drawn over it). Sheet
    names are free text (a shape called "left ear"), so the records are kept as data,
    never parsed back from the page.

    The page is the piece's drawing (:func:`envelopelab.export.piece_art.piece_art`, its
    label block included) plus :data:`MARGIN` round it, and a bottom margin tall enough for
    the footer. The piece's outline on the page is its sheet outline turned ``turn_deg``
    and moved by ``origin_mm``.
    """
    from envelopelab.export.piece_art import piece_art
    from envelopelab.report.pdf import PdfCanvas

    canvas: PdfCanvas | None = None
    written: list[dict[str, object]] = []
    margin = MARGIN * PT_PER_M
    for tpage in tfile.pages:
        sheet = tpage.sheet
        fit = roll_fit(sheet.cut, roll_width)
        art = piece_art(tpage, fit.angle, roll_width)
        fx0, fy0, fx1, fy1 = art.frame
        width = fx1 - fx0 + 2 * margin
        text = _roll_text(fit.angle, width, roll_width)
        lines, fsize = _footer_lines(text, width - 18.0)
        bottom = _footer_height(lines, fsize)
        size = (width, fy1 - fy0 + margin + bottom)
        if canvas is None:
            canvas = PdfCanvas(size)
        else:
            canvas.new_page(size)
        over = ",".join(o.source for o in tpage.overlays if o.source) or "-"
        canvas.comment(f"PAGE {sheet.name} 1 1 {fit.angle:g} {over}")
        dx, dy = margin - fx0, bottom - fy0
        art.recorder.replay(canvas, dx, dy)
        if art.band is not None:
            b = art.band
            canvas.comment(
                f"LABELS {b[0] + dx:.2f} {b[1] + dy:.2f} {b[2] + dx:.2f} {b[3] + dy:.2f}"
            )
        fits = width <= roll_width * PT_PER_M + 1e-6
        _draw_footer(canvas, width, lines, fsize, BLUE if fits else RED)
        written.append(
            {
                "sheet": sheet.name,
                "band": 1,
                "bands": 1,
                "turn_deg": fit.angle,
                "across_roll_mm": round(width / PT_PER_M * 1000.0, 1),
                "along_roll_mm": round(size[1] / PT_PER_M * 1000.0, 1),
                "origin_mm": [round(dx / PT_PER_M * 1000.0, 3), round(dy / PT_PER_M * 1000.0, 3)],
                "markings": [o.source for o in tpage.overlays if o.source],
            }
        )
        if tpage.gore is not None:
            written[-1]["gore"] = tpage.gore
    if canvas is None:
        raise ValueError(f"template {tfile.name} has no pages")
    canvas.save(path)
    return written


# Nested sheets (ADR-0062)

#: File-name suffix of a pack's nested sheets (after the design slug).
NESTED_SUFFIX = "nested-roll.pdf"


def nested_file_name(name: str) -> str:
    """The nested sheets' file name of a design called ``name``."""
    return f"{slug(name)}-{NESTED_SUFFIX}"


def nest_templates(
    files: Sequence[TemplateFile], roll_width: float, settings: NestSettings | None = None
) -> NestLayout:
    """Nest every template page's piece on shared sheets of the roll
    (:func:`envelopelab.export.nesting.nest`); each piece is keyed by its template file.
    A piece's footprint is its cut outline and, at a turn where some of its labels do not
    fit inside it, its label block (:func:`envelopelab.export.piece_art.piece_art`).

    Parameters
    ----------
    files : sequence of TemplateFile
        The pack's template files (one page each, :func:`template_files`).
    roll_width : float
        Print roll width, m.
    settings : NestSettings, optional
        Gap and longest sheet.
    """
    from envelopelab.export.nesting import nest
    from envelopelab.export.piece_art import piece_art

    pages = {t.name: t.pages[0] for t in files}

    def extra(name: str, angle: float) -> list[FloatArray]:
        band = piece_art(pages[name], angle, roll_width).band_outline()
        return [] if band is None else [band]

    return nest([(t.name, t.pages[0].sheet.cut) for t in files], roll_width, settings, extra=extra)


def write_nested_pdf(
    files: Sequence[TemplateFile], layout: NestLayout, path: str | Path
) -> list[dict[str, object]]:
    """Write the nested sheets of ``layout`` as one PDF, a page per sheet.

    Every page is exactly as wide as the roll (across it) and as long as its pieces need
    (along it). Each piece is drawn as on its own template page
    (:func:`envelopelab.export.piece_art.piece_art`: outlines, marks, header, colours,
    warp arrow, legend, both calibration lines, every label inside the piece or its label
    band), turned and placed as the layout says. The page stream carries ``%NEST <k> <n>
    <pieces>`` and, before each piece, ``%PLACE <template> <sheet> <turn> <markings>``
    (and ``%LABELS x0 y0 x1 y1`` for a label block) for :mod:`envelopelab.export.qa`.

    Parameters
    ----------
    files : sequence of TemplateFile
        The template files the layout was made from.
    layout : NestLayout
        The nesting (:func:`nest_templates`).
    path : str or Path
        Output file.

    Returns
    -------
    list of dict
        Per page: ``across_roll_mm``, ``along_roll_mm`` and ``placements`` (``template``,
        ``sheet``, ``turn_deg``, ``origin_mm``, ``markings``).
    """
    from envelopelab.export.piece_art import piece_art
    from envelopelab.report.pdf import PdfCanvas

    if not layout.sheets:
        raise ValueError("no nested sheets to write")
    pages = {t.name: t.pages[0] for t in files}
    canvas: PdfCanvas | None = None
    written: list[dict[str, object]] = []
    count = len(layout.sheets)
    for k, nested in enumerate(layout.sheets, start=1):
        size = (nested.width * PT_PER_M, nested.length * PT_PER_M)
        if canvas is None:
            canvas = PdfCanvas(size)
        else:
            canvas.new_page(size)
        canvas.comment(f"NEST {k} {count} {len(nested.placements)}")
        records: list[dict[str, object]] = []
        for placed in nested.placements:
            tpage = pages[placed.name]
            sheet = tpage.sheet
            marks = [o.source for o in tpage.overlays if o.source]
            canvas.comment(
                f"PLACE {placed.name} {sheet.name} {placed.angle:g} {','.join(marks) or '-'}"
            )
            art = piece_art(tpage, placed.angle, layout.roll_width)
            ox, oy = placed.origin
            dx, dy = ox * PT_PER_M, oy * PT_PER_M
            art.recorder.replay(canvas, dx, dy)
            if art.band is not None:
                b = art.band
                canvas.comment(
                    f"LABELS {b[0] + dx:.2f} {b[1] + dy:.2f} {b[2] + dx:.2f} {b[3] + dy:.2f}"
                )
            record: dict[str, object] = {
                "template": placed.name,
                "sheet": sheet.name,
                "turn_deg": placed.angle,
                "origin_mm": [round(ox * 1000.0, 3), round(oy * 1000.0, 3)],
                "markings": marks,
            }
            if tpage.gore is not None:
                record["gore"] = tpage.gore
            records.append(record)
        written.append(
            {
                "across_roll_mm": round(nested.width * 1000.0, 1),
                "along_roll_mm": round(nested.length * 1000.0, 1),
                "placements": records,
            }
        )
        text = (
            f"NESTED SHEET {k} OF {count} - {len(nested.placements)} pieces at 1:1 - the full "
            f"{nested.width * 1000:.0f} mm roll across, {nested.length * 1000:.0f} mm along - "
            "print at 100 %, page width across the roll, do not rotate; cut the templates "
            "apart on their cut lines"
        )
        lines, fsize = _footer_lines(text, size[0] - 18.0)
        _draw_footer(canvas, size[0], lines, fsize, BLUE)
    assert canvas is not None
    canvas.save(path)
    return written


def describe_nesting(files: Sequence[TemplateFile], nested: NestLayout) -> str:
    """The nested sheets in one line: pieces, sheets, roll used, against one page each."""
    alone = {t.name: page_size(t.pages[0], nested.roll_width)[1] for t in files}
    placed = [p.name for s in nested.sheets for p in s.placements]
    text = (
        f"{len(placed)} template pieces nested on {len(nested.sheets)} roll-wide sheets, "
        f"{nested.length * 1000:.0f} mm of roll (one page each: {len(placed)} sheets, "
        f"{sum(alone[n] for n in placed) * 1000:.0f} mm)"
    )
    if nested.not_nested:
        text += f"; {len(nested.not_nested)} printed from their own template only"
    return text
