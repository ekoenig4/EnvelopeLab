"""1:1 pattern templates of a build pack (PDF): one file per piece, one page per file.

Every template is written in the pack's ``print/`` folder (:data:`PRINT_DIR`, pack format
5, ADR-0064), so the files to send to the printer are that folder and nothing else; the
names below are relative to it. Every piece to cut gets its own PDF, as a builder cuts
them (ADR-0038), except identical special-shape skin pieces, which share one (below):

* ``<slug>-panel-<R>.pdf``: envelope row ``R`` (cut once per gore), printed once
  (ADR-0074): every gore's special-shape and overlay markings for the row are drawn on
  it, each labelled with its shape and gore (footprint lines, side ticks, numbered match
  marks, feed holes), to mark each cut panel of those gores before assembly; a half-gore
  row's two halves each carry the markings on their side;
* ``<slug>-parachute-panel.pdf``, ``<slug>-parachute-centre.pdf``: the parachute pieces;
* ``<slug>-<shape>-<piece>.pdf``: every skin piece of every special shape, except that
  identical pieces share one template (pack format 6, ADR-0066): pieces whose outlines
  agree within 1 mm when moved, turned or turned over (a mirrored appendage's pieces and
  its twin's, a repeated shape's, the two sides of a symmetric shape) are cut from the
  first one's file, whose page gives the total cut count, lists every piece it cuts
  (and which are cut with the template turned over), and carries every piece's match
  marks and sewing directions moved onto its outline (``3 / 6`` where they differ);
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

A scale model's pages (:mod:`envelopelab.export.scale_model`, ADR-0062) are instead one
sheet of the chosen paper each (:func:`paper_layout`): portrait or landscape, the piece
centred and turned to fit the printable area, the header, legend and calibration lines
laid out in that area round a small piece, and a footer with the scale and paper; a piece
larger than the printable area is drawn on a page grown to hold it and said so in red.

On a roll page every label is placed legibly (:mod:`envelopelab.export.piece_art`,
ADR-0083, ADR-0084): inside the piece, clear of every line and other label, at 8 pt or
more; what does not fit goes in one label block that may hang past the cut line, so the
page may be larger than the piece and its margin by that block.

With nesting on (ADR-0082) the pack also has ``<slug>-nested-roll.pdf`` at its top (not
in ``print/``, which keeps one file per piece): every template page's piece once more,
nested several to a page across the full roll width (:mod:`envelopelab.export.nesting`,
:func:`write_nested_pdf`), so fewer sheets need printing. A piece that cannot share a
sheet is printed from its own template only. For a scale model the pieces are nested on
sheets of its paper instead, ``<slug>-nested-paper.pdf`` (ADR-0085), each sheet with
one pair of calibration lines for all its pieces (:func:`nest_templates`).

A page shows the cut outline (solid), the sewn outline (dotted), each marking in its own
dash pattern and match-mark symbol (footprint lines, match marks, feed holes, side
ticks; :data:`FEATURE_STYLES`, so the page reads in black and white, ADR-0074), the
finished widths and height as dimension lines with end ticks, the panel letter, cut
count, fabric and finished size, the panel colours when the design has them (a swatch
per colour and which gores or pieces to cut in each, ADR-0055; preceded by a ``%COLOURS
<line>`` comment), the warp (UP) arrow, a legend, and two calibration lines, across and
along the page. Their labels are generated from the lengths that draw them; each line is
preceded by a ``%CAL L T`` or ``%CALV L T`` comment in the page stream so that
:mod:`envelopelab.export.qa` can measure it, and each page by ``%PAGE <sheet> 1 1 <turn>
<marking sheets drawn over it>``."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from envelopelab.solvers.membrane import FloatArray

if TYPE_CHECKING:
    from envelopelab.export.build_pack import Sheet
    from envelopelab.export.nesting import NestLayout, NestSettings
    from envelopelab.export.piece_art import Recorder
    from envelopelab.export.scale_model import ScaleModel, Tiling
    from envelopelab.features.primitives import DesignCheck
    from envelopelab.report.pdf import PdfCanvas

PT_PER_M = 72.0 / 0.0254
#: Points per millimetre.
MM_PT = PT_PER_M / 1000.0
#: Folder of a pack that holds every printable 1:1 template (pack format 5, ADR-0064): the
#: files to send to the printer, and nothing else.
PRINT_DIR = "print"
MARGIN = 0.02  # m round the cut outline (the header, legend and scales sit inside the piece)
CAL_LENGTHS = (0.5, 0.3, 0.2, 0.1)  # m, the longest that fits is drawn
#: Note lines drawn under a page's header (the sheet's first notes; all are in its DXF).
MAX_NOTES = 8
BLACK = (0.0, 0.0, 0.0)
RGB = tuple[float, float, float]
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
    #: Lines to cut along (heavy dash-dot): a standardized piece's own trim line
    #: (ADR-0067).
    trims: list[FloatArray] = field(default_factory=list)
    #: Where the label goes (m; None: the middle of the lines).
    label_at: tuple[float, float] | None = None


@dataclass
class TemplatePage:
    """One piece on its page: the sheet, its big title and the markings drawn over it."""

    sheet: Sheet
    title: str
    overlays: list[Overlay] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: The gore of a page drawn for one panel of a row (None: every gore's; no pack page
    #: is drawn for one gore since ADR-0074): the page shows that panel's colour only.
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
    #: ``"rim"``: a standardized group's rim page (mark only, ADR-0067); else "".
    kind: str = ""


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


def _marking_notes(marks: Sequence[Sheet], count: int, letter: str) -> list[str]:
    """The notes of a row template that carries special-shape marks (ADR-0074): which
    shape is marked on which gore's panel, and the shapes' own marking notes."""
    from envelopelab.export.build_pack import wrap_list

    if not marks:
        return []
    where = [f"{m.name.split('-mark-')[0]} on gore {m.piece.split()[1]}" for m in marks]
    notes = wrap_list(
        f"MARKINGS (mark each on its own gore's panel only, of the {count} panels {letter}):",
        list(dict.fromkeys(where)),
    )
    for m in marks:
        notes += [n for n in m.notes if n not in notes]
    return notes


def _clip_overlay(ov: Overlay, side: str) -> Overlay | None:
    """The part of a row's marking on one half of a half-gore panel (``side`` "left":
    x <= 0, "right": x >= 0; m): lines cut at the centre seam, holes and marks by their
    centres. None when nothing of it lies on that half."""
    sign = -1.0 if side == "left" else 1.0

    def keep(x: float) -> bool:
        return sign * x >= -1e-9

    def clip(line: FloatArray) -> list[FloatArray]:
        pts = np.asarray(line, dtype=np.float64)
        out: list[list[FloatArray]] = [[]]
        for a, b in zip(pts[:-1], pts[1:], strict=True):
            ina, inb = keep(float(a[0])), keep(float(b[0]))
            if ina:
                out[-1].append(a)
            if ina != inb:
                t = float(a[0]) / (float(a[0]) - float(b[0]))
                cross = a + t * (b - a)
                out[-1].append(cross)
                if ina:
                    out.append([])
        if len(pts) and keep(float(pts[-1][0])):
            out[-1].append(pts[-1])
        return [np.asarray(run) for run in out if len(run) >= 2]

    lines = [run for ln in ov.lines for run in clip(ln)]
    trims = [run for ln in ov.trims for run in clip(ln)]
    ticks = [t for t in ov.ticks if all(keep(float(q[0])) for q in np.asarray(t))]
    holes = [h for h in ov.holes if keep(h[0])]
    cuts = [h for h in ov.hole_cuts if keep(h[0])]
    marks = [m for m in ov.marks if keep(m[0])]
    if not (lines or trims or ticks or holes or cuts or marks):
        return None
    return Overlay(ov.label, lines, holes, cuts, marks, ticks, ov.source, trims, ov.label_at)


def _rim_pages(stem: str, first: Sheet, others: Sequence[Sheet]) -> list[TemplateFile]:
    """The rim pages of a standardized group (ADR-0067): one *mark only* page per rim line
    (pieces whose rim lines fall on each other share one), showing the bottom of the
    template with that rim's sew line, trim line and match marks."""

    from envelopelab.export.build_pack import (
        RIM_PAGE_MARGIN,
        SHARE_TOLERANCE,
        SHARED_MARK_MERGE,
        clip_below,
        same_line,
        trim_lines,
        wrap_list,
    )

    # Full-size distances times the mark scale (a scale model's are smaller).
    merge = SHARED_MARK_MERGE * first.mark_scale
    margin = RIM_PAGE_MARGIN * first.mark_scale

    def moved_marks(x: Sheet) -> list[tuple[float, float, str]]:
        if not x.marks:
            return []
        xy = np.asarray([(a, b) for a, b, _t in x.marks], dtype=np.float64)
        if x.motion is not None:
            xy = x.motion.apply(xy)
        return [(float(q[0]), float(q[1]), t) for q, (_a, _b, t) in zip(xy, x.marks, strict=True)]

    def same_marks(a: list[tuple[float, float, str]], b: list[tuple[float, float, str]]) -> bool:
        # The same numbers at the same places: one page marks both pieces right.
        if len(a) != len(b):
            return False
        return all(
            any(t == u and abs(x - p) + abs(y - q) < merge for p, q, u in b) for x, y, t in a
        )

    rims: list[tuple[FloatArray, FloatArray, list[Sheet], list[tuple[float, float, str]]]] = []
    for x in [first, *others]:
        if not (x.trimmed or x is first):
            continue
        sew, trim = trim_lines(x)
        marks_x = moved_marks(x)
        same = next(
            (
                r
                for r in rims
                if same_line(r[0], sew, SHARE_TOLERANCE) and same_marks(r[3], marks_x)
            ),
            None,
        )
        if same is not None:
            same[2].append(x)
        else:
            rims.append((sew, trim, [x], marks_x))
    template = first.template_cut if first.template_cut is not None else first.cut
    top = max(float(max(r[0][:, 1].max(), r[1][:, 1].max())) for r in rims) + margin
    crop = clip_below(template, top)
    out: list[TemplateFile] = []
    for k, (sew, trim, pieces, marks) in enumerate(rims, 1):
        names = ", ".join(x.piece for x in pieces)
        sheet = replace(
            first,
            piece=f"{first.piece} rim {k}",
            cut_count=0,
            finished=crop,
            cut=crop,
            edges={},
            marks=[],
            lines=[],
            holes=[],
            hole_cuts=[],
            ticks=[],
            texts=[
                (
                    float(crop[:, 0].mean()),
                    top - 0.3 * margin,
                    "lay on the cut piece: sides on its sides",
                )
            ],
            notes=[
                f"MARK ONLY: RIM {k} of {len(pieces)} pieces cut from "
                f"{stem}-{piece_name(first.name)}.pdf",
                "lay it on the cut piece, sides on its sides; mark the rim (dashed) and the "
                "match marks; trim along the heavy dash-dot TRIM line",
            ]
            + (
                wrap_list(
                    "TURN THIS PAGE OVER too for",
                    [x.piece for x in pieces if x.turned_over],
                )
                if any(x.turned_over for x in pieces)
                else []
            )
            + wrap_list("for", [x.piece for x in pieces])
            + [f"{x.piece}: {n}" for x in pieces for n in x.notes if "rim marks" in n],
            template_cut=None,
        )
        label_at = sew[len(sew) // 2]
        overlay = Overlay(
            f"RIM {k}",
            [sew],
            marks=marks,
            source=pieces[0].name,
            trims=[trim],
            label_at=(float(label_at[0]), float(label_at[1]) + 0.25 * margin),
        )
        more = [Overlay(x.piece, source=x.name) for x in pieces[1:]]
        out.append(
            TemplateFile(
                f"{stem}-{piece_name(first.name)}-rim-{k}.pdf",
                f"special shape: rim of {names} (mark only, standardized)",
                [TemplatePage(sheet, f"RIM {k} ({len(pieces)} PIECES)", [overlay, *more])],
                kind="rim",
            )
        )
    return out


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
        # Every shape's marks on this row, gore by gore, drawn on the one template
        # (ADR-0074): each is labelled with its shape and gore.
        marks = [
            m
            for g in sorted(g for (r, g) in by_panel if r == letter)
            for m in by_panel[(letter, g)]
        ]
        overlays = [_overlay(m) for m in marks]
        notes = _marking_notes(marks, row.cut_count, letter)
        shapes = sorted({m.name.split("-mark-")[0] for m in marks})
        marked = f", marked for {', '.join(shapes)}" if shapes else ""
        if not halved:
            files.append(
                TemplateFile(
                    f"{stem}-panel-{letter}.pdf",
                    f"panel {letter}, cut {row.cut_count}{marked}",
                    [TemplatePage(row, f"PANEL {letter}", overlays, notes)],
                )
            )
        for half in pieces if halved else []:
            side = half.name.rsplit("-", 2)[-2]  # envelope-row-C-left-half
            # A half gore carries the marks on its side of the centre seam.
            own = [o for o in (_clip_overlay(ov, side) for ov in overlays) if o is not None]
            files.append(
                TemplateFile(
                    f"{stem}-panel-{letter}-{side}-half.pdf",
                    f"panel {letter} {side} half (half gore), cut {half.cut_count}{marked}",
                    [TemplatePage(half, f"PANEL {letter} - {side.upper()} HALF", own, notes)],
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
    # Identical skin pieces share one template (ADR-0066): it is the first piece's file.
    sharing: dict[str, list[Sheet]] = {}
    for s in sheets:
        if s.kind == "skin piece" and s.template:
            sharing.setdefault(s.template, []).append(s)
    for s in sheets:
        if s.kind != "skin piece" or s.template:
            continue
        shape = s.name.rsplit("-", 1)[0]
        others = sharing.get(s.name, [])
        if not others:
            files.append(
                TemplateFile(
                    f"{stem}-{piece_name(s.name)}.pdf",
                    f"special shape {shape}: skin piece {s.piece}, cut {s.cut_count}",
                    [TemplatePage(s, s.piece.upper())],
                )
            )
            continue
        from envelopelab.export.build_pack import shared_sheet

        page = shared_sheet(s, others)
        every = [s, *others]
        shape_list = ", ".join(dict.fromkeys(x.name.rsplit("-", 1)[0] for x in every))
        turned = sum(x.turned_over for x in every)
        files.append(
            TemplateFile(
                f"{stem}-{piece_name(s.name)}.pdf",
                f"special shape {shape_list}: skin pieces {', '.join(x.piece for x in every)} "
                f"(one template{f', {turned} cut turned over' if turned else ''}), "
                f"cut {page.cut_count}",
                [
                    TemplatePage(
                        page,
                        f"{s.piece.upper()} ({len(every)} PIECES)",
                        # The other pieces are drawn on this page (as one with the first).
                        [Overlay(x.piece, source=x.name) for x in others],
                    )
                ],
            )
        )
        if s.template_cut is not None:  # standardized: each rim on a page of its own
            files += _rim_pages(stem, s, others)
    # Every template lies in the print folder (format 5): its path in the pack is its name.
    return [TemplateFile(f"{PRINT_DIR}/{t.name}", t.description, t.pages, t.kind) for t in files]


def shape_piece_files(name: str, sheets: Sequence[Sheet], shape: str) -> list[str]:
    """The template files a special shape's skin pieces are cut from, in order (a
    template shared with identical pieces once, ADR-0066)."""
    stem = slug(name)
    names = [
        f"{PRINT_DIR}/{stem}-{piece_name(s.template or s.name)}.pdf"
        for s in sheets
        if s.kind == "skin piece" and s.name.rsplit("-", 1)[0] == shape
    ]
    return list(dict.fromkeys(names))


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
    corner (m) of the turned cut outline, ``offset`` (m; :data:`MARGIN` on a roll page)
    inside the page's corner. ``fits`` is False for a piece larger than its paper sheet
    (a scale-model page, :func:`paper_layout`)."""

    angle: float
    width: float
    height: float
    origin: tuple[float, float]
    offset: tuple[float, float] = (MARGIN, MARGIN)
    fits: bool = True

    def to_page(self, x: float, y: float) -> tuple[float, float]:
        """Page coordinates (pt) of the sheet point ``(x, y)`` (m)."""
        ((px, py),) = turn_points(np.array([[x, y]]), self.angle)
        return (
            (float(px) - self.origin[0] + self.offset[0]) * PT_PER_M,
            (float(py) - self.origin[1] + self.offset[1]) * PT_PER_M,
        )


def layout(sheet: Sheet, roll_width: float) -> PageLayout:
    """The page of ``sheet`` on a roll ``roll_width`` m wide (:func:`roll_fit`): always
    the whole piece on one page, the page's width across the roll and height along it."""
    fit = roll_fit(sheet.cut, roll_width)
    lo = turn_points(sheet.cut, fit.angle).min(axis=0)
    return PageLayout(fit.angle, fit.across, fit.along, (float(lo[0]), float(lo[1])))


#: Shortest page of a print size with only a width, m (the 100 mm calibration line along
#: the page, the header and the legend fit; source: assumed).
STRIP_MIN_LENGTH = 0.18


def paper_layout(sheet: Sheet, model: ScaleModel) -> PageLayout:
    """The page of an already scaled ``sheet`` on one sheet of the model's paper
    (:func:`envelopelab.export.scale_model.paper_fit`): the page is the paper, portrait
    or landscape, with the turned piece centred on it. A piece larger than the printable
    area stays whole on a page grown to hold it (with the margin all round), and is
    flagged (``fits`` False; the page says so in red)."""
    from envelopelab.export.scale_model import paper_fit

    fit = paper_fit(sheet.cut, model.printable)
    pw = model.paper.width
    # Only a width set: each page is as long as its piece and the margins, and long
    # enough for the calibration line along it, its header and legend.
    ph = model.paper.height if model.paper.height is not None else STRIP_MIN_LENGTH
    if fit.landscape:
        pw, ph = ph, pw
    pw = max(pw, fit.width + 2 * model.margin)
    ph = max(ph, fit.height + 2 * model.margin)
    lo = turn_points(sheet.cut, fit.angle).min(axis=0)
    offset = ((pw - fit.width) / 2, (ph - fit.height) / 2)
    return PageLayout(fit.angle, pw, ph, (float(lo[0]), float(lo[1])), offset, fit.fits)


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


#: Dash pattern of the sew (finished) line: dots (pt; ADR-0074).
SEW_DASH = (1.0, 2.0)
#: Dash pattern of a trim line: heavy dash-dot (pt; ADR-0074).
TRIM_DASH = (10.0, 3.0, 2.0, 3.0)
#: Line patterns (pt) and mark symbols of the markings on one page, in order, so that
#: each shape's sewing line and marks are told apart without colour (ADR-0074).
FEATURE_STYLES: tuple[tuple[tuple[float, ...], str], ...] = (
    ((6.0, 3.0), "cross"),
    ((2.0, 2.0), "x"),
    ((8.0, 2.0, 2.0, 2.0), "circle"),
    ((12.0, 4.0), "square"),
    ((6.0, 2.0, 1.5, 2.0, 1.5, 2.0), "triangle"),
    ((3.0, 1.5), "diamond"),
)


def _inside(points: FloatArray, outline: FloatArray) -> np.ndarray:
    """Which ``points`` (m) lie inside the closed ``outline`` (m; even-odd rule)."""
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    ax, ay = outline[:, 0], outline[:, 1]
    bx, by = np.roll(ax, -1), np.roll(ay, -1)
    crosses = (ay > y) != (by > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = ax + (y - ay) * (bx - ax) / (by - ay)
    out: np.ndarray = (np.count_nonzero(crosses & (x < at), axis=1) % 2) == 1
    return out


def _label_point(points: FloatArray, outline: FloatArray) -> FloatArray:
    """Where a marking's label goes (m): the middle of its points that lie on the piece
    (a footprint line crosses several panels: the label goes on this one's part), else
    their mean."""
    pts = np.asarray(points, dtype=np.float64)
    on = pts[_inside(pts, np.asarray(outline, dtype=np.float64))]
    if not len(on):
        out: FloatArray = pts.mean(axis=0)
        return out
    mean = on.mean(axis=0)
    picked: FloatArray = on[int(np.argmin(np.hypot(*(on - mean).T)))]
    return picked


def _has_marks(ov: Overlay) -> bool:
    """Whether a marking draws anything (a shared piece's entry draws nothing)."""
    return bool(ov.lines or ov.holes or ov.hole_cuts or ov.marks or ov.ticks or ov.trims)


def _symbol(canvas: PdfCanvas | Recorder, kind: str, x: float, y: float, r: float) -> None:
    """A mark symbol of half-size ``r`` (pt) centred on ``(x, y)``: its centre is the
    mark (a cross's crossing, a circle's or square's middle)."""
    if kind == "cross":
        canvas.line(x - r, y, x + r, y, color=RED, width=0.8)
        canvas.line(x, y - r, x, y + r, color=RED, width=0.8)
        return
    if kind == "x":
        canvas.line(x - r, y - r, x + r, y + r, color=RED, width=0.8)
        canvas.line(x - r, y + r, x + r, y - r, color=RED, width=0.8)
        return
    if kind == "circle":
        a = np.linspace(0.0, 2 * math.pi, 25)
        canvas.polygon(
            list(zip(x + 0.8 * r * np.cos(a), y + 0.8 * r * np.sin(a), strict=True)),
            stroke=RED,
            width=0.8,
        )
    elif kind == "square":
        q = 0.7 * r
        canvas.polygon(
            [(x - q, y - q), (x + q, y - q), (x + q, y + q), (x - q, y + q)], stroke=RED, width=0.8
        )
    elif kind == "triangle":
        canvas.polygon(
            [(x - r, y - 0.6 * r), (x + r, y - 0.6 * r), (x, y + r)], stroke=RED, width=0.8
        )
    else:  # diamond
        canvas.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], stroke=RED, width=0.8)
    canvas.line(x - 0.25 * r, y, x + 0.25 * r, y, color=RED, width=0.6)  # the centre
    canvas.line(x, y - 0.25 * r, x, y + 0.25 * r, color=RED, width=0.6)


def _end_ticks(
    canvas: PdfCanvas,
    a: tuple[float, float],
    b: tuple[float, float],
    h: float,
    colour: RGB = BLUE,
) -> None:
    """Short ticks square to the line ``ab`` at both ends (a dimension line; pt)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / n * h, dx / n * h
    for x, y in (a, b):
        canvas.line(x - nx, y - ny, x + nx, y + ny, color=colour, width=0.8)


#: Text size of a roll page's footer, pt (shrunk to the minimum on a narrow page).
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
    tfile: TemplateFile,
    path: str | Path,
    roll_width: float,
    model: ScaleModel | None = None,
    max_length: float | None = None,
) -> list[dict[str, object]]:
    """Write one template file; returns a record of every page written (sheet, band,
    bands, turn, size, markings drawn over it; on a roll page, where the piece is on the
    page). Sheet names are free text (a shape called "left ear"), so the records are kept
    as data, never parsed back from the page.

    ``max_length`` (m; None: no limit) is the longest page on stock of any length: the
    full-size roll, or a model's paper with only a width. A piece whose page would be
    longer is printed on consecutive overlapping pages no longer than that (ADR-0087,
    :func:`_write_roll_split`; on paper, :func:`_write_tiles`).

    A roll page is the piece's drawing (:func:`envelopelab.export.piece_art.piece_art`,
    every label placed legibly, its label block included) plus :data:`MARGIN` round it,
    and a bottom margin tall enough for the footer; the piece's outline on the page is
    its sheet outline turned ``turn_deg`` and moved by ``origin_mm``. With a scale
    ``model`` the sheets are already at model size and every page is one sheet of its
    paper (:func:`paper_layout`) instead of a roll page."""
    from envelopelab.report.pdf import PdfCanvas

    canvas: PdfCanvas | None = None
    written: list[dict[str, object]] = []
    for tpage in tfile.pages:
        if model is None:
            canvas = _write_roll_page(canvas, tpage, roll_width, written, max_length)
            continue
        sheet = tpage.sheet
        lay = paper_layout(sheet, model)
        length = max_length if model.paper.height is None else None
        if (model.tile and not lay.fits) or (
            lay.fits and length is not None and lay.height > length + 1e-9
        ):
            # A piece larger than the paper, split across overlapping sheets (ADR-0073),
            # or longer than the longest page of paper with only a width (ADR-0087).
            canvas = _write_tiles(canvas, tpage, model, written, length)
            continue
        size = (lay.width * PT_PER_M, lay.height * PT_PER_M)
        if canvas is None:
            canvas = PdfCanvas(size)
        else:
            canvas.new_page(size)
        over = ",".join(o.source for o in tpage.overlays if o.source) or "-"
        canvas.comment(f"PAGE {sheet.name} 1 1 {lay.angle:g} {over}")
        record: dict[str, object] = {
            "sheet": sheet.name,
            "band": 1,
            "bands": 1,
            "turn_deg": lay.angle,
            "page_width_mm": round(lay.width * 1000.0, 1),
            "page_height_mm": round(lay.height * 1000.0, 1),
            "fits_paper": lay.fits,
            "markings": [o.source for o in tpage.overlays if o.source],
        }
        written.append(record)
        if tpage.gore is not None:
            written[-1]["gore"] = tpage.gore
        m = model.margin * PT_PER_M
        frame = (m, m, size[0] - m, size[1] - m)
        _draw_page(canvas, tpage, lay.to_page, size, 0, 1, frame)
        _draw_paper(canvas, lay, size, model)
    if canvas is None:
        raise ValueError(f"template {tfile.name} has no pages")
    canvas.save(path)
    return written


def _write_roll_page(
    canvas: PdfCanvas | None,
    tpage: TemplatePage,
    roll_width: float,
    written: list[dict[str, object]],
    max_length: float | None = None,
) -> PdfCanvas:
    """One piece's 1:1 roll page (ADR-0082, ADR-0083): its drawing replayed inside the
    margin, its footer, and a record appended to ``written``. A page longer than
    ``max_length`` (m) is split along the piece instead (:func:`_write_roll_split`)."""
    from envelopelab.export.piece_art import piece_art
    from envelopelab.report.pdf import PdfCanvas

    margin = MARGIN * PT_PER_M
    sheet = tpage.sheet
    fit = roll_fit(sheet.cut, roll_width)
    art = piece_art(tpage, fit.angle, roll_width)
    fx0, fy0, fx1, fy1 = art.frame
    width = fx1 - fx0 + 2 * margin
    text = _roll_text(fit.angle, width, roll_width)
    lines, fsize = _footer_lines(text, width - 18.0)
    bottom = _footer_height(lines, fsize)
    size = (width, fy1 - fy0 + margin + bottom)
    if max_length is not None and size[1] > max_length * PT_PER_M + 1e-6:
        return _write_roll_split(canvas, tpage, fit, roll_width, max_length, written)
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
        canvas.comment(f"LABELS {b[0] + dx:.2f} {b[1] + dy:.2f} {b[2] + dx:.2f} {b[3] + dy:.2f}")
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
    return canvas


#: Inset of a split page's calibration lines from the page's edges, m: the line along the
#: page runs up the left margin, clear of the piece's drawing (source: assumed).
SPLIT_CAL_INSET = 0.008


def _split_footer(name: str, k: int, n: int, text: str) -> str:
    """The footer of page ``k`` of ``n`` of piece ``name`` split along its length, over
    its roll footer ``text``."""
    from envelopelab.export.scale_model import TILE_OVERLAP

    return (
        f"{name} - PAGE {k} OF {n} ALONG THE PIECE (page 1 at its foot) - {text} - pages "
        f"overlap {TILE_OVERLAP * 1000:.0f} mm: trim one on the dashed line, lay it on the "
        "next matching the crosses, tape"
    )


def _split_cuts(
    boxes: FloatArray, height: float, room: float, overlap: float
) -> list[tuple[float, float]]:
    """Where a drawing ``height`` pt tall is cut into pages showing at most ``room`` pt of
    it each, overlapping by ``overlap`` pt: the (bottom, top) of every page's window, pt
    from the drawing's foot. Each cut is as high as it can be with every text box
    (``boxes``, rows x0, y0, x1, y1, pt from the foot) whole on one page and clear of
    the overlap (the join line runs through it); a cut only that low, or none, is taken
    at its highest."""
    lo, hi = boxes[:, 1], boxes[:, 3]
    out: list[tuple[float, float]] = []
    start = 0.0
    while start + room < height - 1e-6:
        top = start + room
        for t in np.arange(start + room, start + 0.5 * room + overlap, -1.0):
            if bool(np.all((hi <= t - overlap) | (lo >= t))):
                top = float(t)
                break
        out.append((start, top))
        start = top - overlap
    out.append((start, height))
    return out


def _write_roll_split(
    canvas: PdfCanvas | None,
    tpage: TemplatePage,
    fit: RollFit,
    roll_width: float,
    max_length: float,
    written: list[dict[str, object]],
) -> PdfCanvas:
    """Write a 1:1 piece whose page is longer than ``max_length`` (m) as consecutive
    pages along it (ADR-0087): the piece is drawn once, without its own calibration
    lines, and each page prints a window of the drawing above a band that holds its
    footer (which page of how many, how the pages join) and one pair of calibration
    lines (ADR-0086), the line along the page up its left margin. Neighbouring windows
    overlap by :data:`envelopelab.export.scale_model.TILE_OVERLAP`, with a join line and
    crosses down the middle of the overlap printed on both pages; the cuts fall where no
    label is split. Appends a record per page."""
    from envelopelab.export.build_pack import BuildPackError
    from envelopelab.export.page_layout import text_box
    from envelopelab.export.piece_art import Recorder, piece_art
    from envelopelab.export.scale_model import TILE_OVERLAP
    from envelopelab.report.pdf import PdfCanvas

    sheet = tpage.sheet
    margin = MARGIN * PT_PER_M
    art = piece_art(tpage, fit.angle, roll_width, calibrate=False)
    fx0, fy0, fx1, fy1 = art.frame
    width = fx1 - fx0 + 2 * margin
    text = _roll_text(fit.angle, width, roll_width)
    widest = _split_footer(sheet.name, 99, 99, text)
    frame = _sheet_frame(width / PT_PER_M, max_length, SPLIT_CAL_INSET, widest, roll=True)
    while frame is None and width < 2.0 * max(roll_width, max_length) * PT_PER_M:
        # A narrow piece: the page is widened until the calibration lines' labels fit.
        width += 0.01 * PT_PER_M
        frame = _sheet_frame(width / PT_PER_M, max_length, SPLIT_CAL_INSET, widest, roll=True)
    if frame is None:
        raise BuildPackError(
            f"{sheet.name}: a page {max_length * 1000:.0f} mm long has no room for its "
            "footer and calibration lines; choose a longer page"
        )
    band = frame.band_top
    room = max_length * PT_PER_M - band - margin
    overlap = TILE_OVERLAP * PT_PER_M
    if room <= 2 * overlap:
        raise BuildPackError(
            f"{sheet.name}: a page {max_length * 1000:.0f} mm long leaves no room for the "
            "piece; choose a longer page"
        )
    texts = [(args, kw) for kind, args, kw in art.recorder.ops if kind == "text"]
    boxes = np.array(
        [
            text_box(x - fx0, y - fy0, t, size, bool(kw.get("bold", False)))
            for (x, y, t, size), kw in texts
        ]
        or np.zeros((0, 4)),
        dtype=np.float64,
    ).reshape(-1, 4)
    cuts = _split_cuts(boxes, fy1 - fy0, room, overlap)
    joins = [top - 0.5 * overlap for _b, top in cuts[:-1]]
    n = len(cuts)
    over = ",".join(o.source for o in tpage.overlays if o.source) or "-"
    fits = width <= roll_width * PT_PER_M + 1e-6
    # The shortest page with room for the calibration line along it.
    shortest = (band + 4.0) / PT_PER_M + CAL_LENGTHS[-1] + SPLIT_CAL_INSET + 1e-3
    for k, (lo, hi) in enumerate(cuts, 1):
        length = max(band + (hi - lo) + margin, shortest * PT_PER_M)
        page = _sheet_frame(width / PT_PER_M, length / PT_PER_M, SPLIT_CAL_INSET, widest, True)
        assert page is not None
        if canvas is None:
            canvas = PdfCanvas((width, length))
        else:
            canvas.new_page((width, length))
        canvas.comment(f"PAGE {sheet.name} 1 1 {fit.angle:g} {over}")
        canvas.comment(f"TILE {k} {n} {k} 1")
        dx, dy = margin - fx0, band - fy0 - lo
        canvas.begin_window((0.0, band, width, hi - lo), (0.0, 0.0))
        shown = Recorder()
        for kind, args, kw in art.recorder.ops:
            if kind == "text":
                x, y, t, size = args
                b = text_box(x - fx0, y - fy0, t, size, bool(kw.get("bold", False)))
                middle = (b[1] + b[3]) / 2
                if middle < lo or (middle >= hi and k < n):
                    continue  # printed whole on another page
            shown.ops.append((kind, args, kw))
        shown.replay(canvas, dx, dy)
        for y in joins:
            if lo <= y <= hi:
                _join_line(canvas, margin, band + y - lo, width - margin, band + y - lo)
        canvas.end_window()
        if art.band is not None:
            b = art.band
            canvas.comment(
                f"LABELS {b[0] + dx:.2f} {b[1] + dy:.2f} {b[2] + dx:.2f} {b[3] + dy:.2f}"
            )
        _draw_sheet_frame(
            canvas,
            page,
            width / PT_PER_M,
            _split_footer(sheet.name, k, n, text),
            BLUE if fits else RED,
        )
        written.append(
            {
                "sheet": sheet.name,
                "band": 1,
                "bands": 1,
                "turn_deg": fit.angle,
                "across_roll_mm": round(width / PT_PER_M * 1000.0, 1),
                "along_roll_mm": round(length / PT_PER_M * 1000.0, 1),
                "origin_mm": [
                    round(dx / PT_PER_M * 1000.0, 3),
                    round(dy / PT_PER_M * 1000.0, 3),
                ],
                "tile": k,
                "tiles": n,
                "tile_row": k,
                "tile_column": 1,
                "markings": [o.source for o in tpage.overlays if o.source],
            }
        )
        if tpage.gore is not None:
            written[-1]["gore"] = tpage.gore
    assert canvas is not None
    return canvas


def _write_tiles(
    canvas: PdfCanvas | None,
    tpage: TemplatePage,
    model: ScaleModel,
    written: list[dict[str, object]],
    length: float | None = None,
) -> PdfCanvas:
    """Write a scale-model piece larger than the paper as overlapping sheets (ADR-0073,
    :func:`envelopelab.export.scale_model.tiling`): the piece is laid out once with the
    margin round it, and each sheet prints one printable-area window of that layout with
    its own header, calibration lines and legend, the join lines and crosses where it
    overlaps its neighbours, and which sheet it is. Appends a record per sheet. On paper
    with only a width, ``length`` (m) is the longest sheet (ADR-0087); the last row's
    sheets are only as long as what is left of the piece."""
    from envelopelab.export.scale_model import TILE_OVERLAP, tiling
    from envelopelab.report.pdf import PdfCanvas

    sheet = tpage.sheet
    tl = tiling(sheet.cut, model, length)
    m = model.margin
    lo = turn_points(sheet.cut, tl.angle).min(axis=0)
    whole = PageLayout(
        tl.angle, tl.width + 2 * m, tl.height + 2 * m, (float(lo[0]), float(lo[1])), (m, m)
    )
    paper_w = model.paper.width
    paper_h = model.paper.height
    over = ",".join(o.source for o in tpage.overlays if o.source) or "-"
    windows = tl.windows()
    for k, (r, c, x0, y0, _x1, y1) in enumerate(windows, 1):
        if paper_h is None:
            # Only a width: each sheet as long as its part of the piece and the margins.
            page = (paper_w, max(STRIP_MIN_LENGTH, min(y1, tl.height) - y0 + 2 * m))
        else:
            page = (paper_h, paper_w) if tl.landscape else (paper_w, paper_h)
        size = (page[0] * PT_PER_M, page[1] * PT_PER_M)
        room = (page[0] - 2 * m, page[1] - 2 * m)
        if canvas is None:
            canvas = PdfCanvas(size)
        else:
            canvas.new_page(size)
        canvas.comment(f"PAGE {sheet.name} 1 1 {tl.angle:g} {over}")
        canvas.comment(f"TILE {k} {tl.count} {r + 1} {c + 1}")
        written.append(
            {
                "sheet": sheet.name,
                "band": 1,
                "bands": 1,
                "turn_deg": tl.angle,
                "page_width_mm": round(page[0] * 1000.0, 1),
                "page_height_mm": round(page[1] * 1000.0, 1),
                "fits_paper": True,
                "tile": k,
                "tiles": tl.count,
                "tile_row": r + 1,
                "tile_column": c + 1,
                "markings": [o.source for o in tpage.overlays if o.source],
            }
        )
        if tpage.gore is not None:
            written[-1]["gore"] = tpage.gore
        # The window of the whole layout this sheet prints, in its pt.
        wx0, wy0 = (m + x0) * PT_PER_M, (m + y0) * PT_PER_M
        mp = m * PT_PER_M
        frame = (wx0, wy0, wx0 + room[0] * PT_PER_M, wy0 + room[1] * PT_PER_M)
        canvas.begin_window((mp, mp, room[0] * PT_PER_M, room[1] * PT_PER_M), (mp - wx0, mp - wy0))
        whole_size = (whole.width * PT_PER_M, whole.height * PT_PER_M)
        _draw_page(canvas, tpage, whole.to_page, whole_size, 0, 1, frame)
        _draw_joins(canvas, tl, m)
        canvas.end_window()
        _draw_tile_footer(canvas, size, model, tl, k, r, c, TILE_OVERLAP)
    assert canvas is not None
    return canvas


def _draw_joins(canvas: PdfCanvas, tl: Tiling, m: float) -> None:
    """The join lines (dashed, down the middle of each overlap) and the crosses along
    them, in the whole layout's pt: they print on both sheets that overlap there."""
    from envelopelab.export.scale_model import TILE_OVERLAP

    ww, wh = tl.window
    for c in range(1, tl.columns):
        x = (m + c * (ww - TILE_OVERLAP) + 0.5 * TILE_OVERLAP) * PT_PER_M
        _join_line(canvas, x, m * PT_PER_M, x, (m + tl.height) * PT_PER_M)
    if math.isfinite(wh):
        for r in range(1, tl.rows):
            y = (m + r * (wh - TILE_OVERLAP) + 0.5 * TILE_OVERLAP) * PT_PER_M
            _join_line(canvas, m * PT_PER_M, y, (m + tl.width) * PT_PER_M, y)


#: Distance between the crosses along a join line, m (source: assumed).
JOIN_CROSS_STEP = 0.04


def _join_line(canvas: PdfCanvas, x0: float, y0: float, x1: float, y1: float) -> None:
    """One join line from ``(x0, y0)`` to ``(x1, y1)`` (pt; across or up the page),
    dashed, with a cross every :data:`JOIN_CROSS_STEP` along it."""
    arm = 3.0 * MM_PT
    canvas.polygon([(x0, y0), (x1, y1)], stroke=GREY, width=0.4, dash=(3.0, 2.0), closed=False)
    if x0 == x1:
        for y in np.arange(y0, y1 + 1e-9, JOIN_CROSS_STEP * PT_PER_M):
            canvas.line(x0 - arm, y, x0 + arm, y, color=GREY, width=0.4)
            canvas.line(x0, y - arm, x0, y + arm, color=GREY, width=0.4)
        return
    for x in np.arange(x0, x1 + 1e-9, JOIN_CROSS_STEP * PT_PER_M):
        canvas.line(x - arm, y0, x + arm, y0, color=GREY, width=0.4)
        canvas.line(x, y0 - arm, x, y0 + arm, color=GREY, width=0.4)


def _draw_tile_footer(
    canvas: PdfCanvas,
    size: tuple[float, float],
    model: ScaleModel,
    tl: Tiling,
    k: int,
    r: int,
    c: int,
    overlap: float,
) -> None:
    """Which sheet this is and how the sheets join, in the bottom margin, and a small map
    of the sheets (this one filled) in the top margin."""
    pw, ph = size
    s = min(max(0.3 * model.margin * PT_PER_M, 5.0), 9.0)
    y = max(0.35 * model.margin * PT_PER_M, 2.0)
    text = (
        f"SCALE MODEL {model.label()} - {model.paper.name} - SHEET {k} OF {tl.count} "
        f"(row {r + 1} of {tl.rows} from the bottom, column {c + 1} of {tl.columns} from the "
        f"left) - print at 100 %; sheets overlap {overlap * 1000:.0f} mm: trim one on the "
        "dashed line, lay it on the next matching the crosses, tape"
    )
    size_t = min(s, 0.9 * (pw - 16.0) / max(len(text), 1) / 0.5)
    canvas.text(8.0, y, text, size=size_t, bold=True, color=BLUE)
    cell = min(0.25 * model.margin * PT_PER_M, 8.0)
    top = ph - 0.5 * model.margin * PT_PER_M + 0.5 * cell * tl.rows
    x0 = pw - 8.0 - cell * tl.columns
    for rr in range(tl.rows):
        for cc in range(tl.columns):
            canvas.rect(
                x0 + cc * cell,
                top - (rr + 1) * cell,
                cell,
                cell,
                fill=BLUE if (rr, cc) == (tl.rows - 1 - r, c) else None,
                stroke=GREY,
            )


def _draw_paper(
    canvas: object, lay: PageLayout, size: tuple[float, float], model: ScaleModel
) -> None:
    """How a scale-model page prints, in its bottom margin: the scale, the paper and
    "print at 100 %"; in red, with the piece's size, when the piece is larger than the
    paper's printable area at any turn."""
    from envelopelab.report.pdf import PdfCanvas

    assert isinstance(canvas, PdfCanvas)
    pw, _ph = size
    colour = BLUE if lay.fits else RED
    s = min(max(0.3 * model.margin * PT_PER_M, 5.0), 9.0)
    y = max(0.35 * model.margin * PT_PER_M, 2.0)
    turn = "upright" if lay.angle == 0.0 else f"piece turned {lay.angle:g} deg"
    text = (
        f"SCALE MODEL {model.label()} - {model.paper.name} - {turn} - print at 100 % "
        "(actual size), check the calibration lines"
        if lay.fits
        else f"LARGER THAN THE {model.paper.name.upper()} PRINTABLE AREA AT {model.label()}: "
        f"page {lay.width * 1000:.0f} x {lay.height * 1000:.0f} mm - choose a smaller scale"
    )
    size_t = min(s, 0.9 * (pw - 16.0) / max(len(text), 1) / 0.5)
    canvas.text(8.0, y, text, size=size_t, bold=not lay.fits, color=colour)


def _draw_page(
    canvas: object,
    tpage: TemplatePage,
    p: Callable[[float, float], tuple[float, float]],
    size: tuple[float, float],
    band: int,
    bands: int,
    frame: tuple[float, float, float, float] | None = None,
) -> None:
    """Draw one piece. The title, cut count, sizes and warp arrow sit inside the piece;
    the header, notes, legend and calibration lines inside ``frame`` (x0, y0, x1, y1 in
    pt; default the piece's own extent on the page), e.g. a paper sheet's printable area
    round a small scale-model piece."""
    from envelopelab.export.build_pack import MM, calibration_label
    from envelopelab.project.colours import colour_rgb
    from envelopelab.report.pdf import PdfCanvas

    assert isinstance(canvas, PdfCanvas)
    sheet = tpage.sheet
    # Text scales with the piece so that it reads on a sheet a metre or more across.
    u = min(max(min(size) / 400.0, 1.0), 12.0)
    pts: Callable[[FloatArray], list[tuple[float, float]]] = lambda a: [  # noqa: E731
        p(float(x), float(y)) for x, y in a
    ]
    canvas.polygon(pts(sheet.cut), stroke=BLACK, width=1.0)
    canvas.polygon(pts(sheet.finished), stroke=GREY, width=0.7, dash=SEW_DASH)
    ang = np.linspace(0.0, 2 * math.pi, 73)
    overlays = [Overlay("", sheet.lines, sheet.holes, sheet.hole_cuts, sheet.marks, sheet.ticks)]
    overlays += tpage.overlays
    # Each marking with something to draw gets its own line pattern and mark symbol, so
    # the shapes on one panel are told apart in black and white (ADR-0074).
    styled = [ov for ov in overlays if _has_marks(ov)]
    placed: list[tuple[float, float]] = []
    for k, ov in enumerate(styled):
        dash, symbol = FEATURE_STYLES[k % len(FEATURE_STYLES)]
        for ln in ov.lines:
            canvas.polygon(pts(ln), stroke=RED, width=1.1, dash=dash, closed=False)
        for x, y, r in ov.holes:  # the finished edge of a feed hole, in the pattern
            ring = np.column_stack((x + r * np.cos(ang), y + r * np.sin(ang)))
            canvas.polygon(pts(ring), stroke=RED, width=0.9, dash=dash)
        for x, y, r in ov.hole_cuts:  # where the hole is cut: solid
            if r > 0.0:
                ring = np.column_stack((x + r * np.cos(ang), y + r * np.sin(ang)))
                canvas.polygon(pts(ring), stroke=BLACK, width=0.8)
        for seg in ov.ticks:
            (ax, ay), (bx, by) = pts(seg)
            canvas.line(ax, ay, bx, by, color=RED, width=0.9)
        for x, y, text in ov.marks:
            cx, cy = p(x, y)
            _symbol(canvas, symbol, cx, cy, 4 * u)
            canvas.text(cx + 6 * u, cy + 6 * u, text, size=3 * u, color=RED)
        for ln in ov.trims:
            canvas.polygon(pts(ln), stroke=BLACK, width=1.6, dash=TRIM_DASH, closed=False)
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
            lx, ly = p(float(centre[0]), float(centre[1]))
            text = ov.label.upper()
            # Labels of markings at the same place (two shapes on different gores at
            # the same height) are stacked, not written over each other.
            while any(
                abs(ly - qy) < 6 * u and abs(lx - qx) < 2.2 * u * len(text) for qx, qy in placed
            ):
                ly -= 6 * u
            placed.append((lx, ly))
            x0 = lx - 1.8 * u * len(text)
            _symbol(canvas, symbol, x0 - 5 * u, ly + 1.5 * u, 2.5 * u)
            canvas.text(x0, ly, text, size=4 * u, bold=True, color=RED)
    for x, y, text in sheet.texts:
        tx, ty = p(x, y)
        canvas.text(tx - 1.3 * u * len(text), ty - 1.5 * u, text, size=3 * u)
    # Finished dimensions in blue, from the drawn edges.
    lo, hi = sheet.finished.min(axis=0), sheet.finished.max(axis=0)
    for name, value in dimensions(sheet) if sheet.kind not in ("skin piece", "overlay") else []:
        if name in sheet.edges:
            e = sheet.edges[name]
            a, b = e[0], e[-1]
            inset = min(0.04, 0.1 * float(hi[1] - lo[1]))
            inset = -inset if name == "top" else inset
            (ax, ay), (bx, by) = (
                p(float(a[0]), float(a[1]) + inset),
                p(float(b[0]), float(b[1]) + inset),
            )
            canvas.line(ax, ay, bx, by, color=BLUE, width=0.8)
            _end_ticks(canvas, (ax, ay), (bx, by), 3 * u)
            mx, my = (ax + bx) / 2, (ay + by) / 2
            canvas.text(mx - 8 * u, my + 2 * u, f"{value * MM:.0f} mm", size=4 * u, color=BLUE)
        else:
            x = float(hi[0]) - min(0.06, 0.15 * float(hi[0] - lo[0]))
            (ax, ay), (bx, by) = p(x, float(lo[1])), p(x, float(hi[1]))
            canvas.line(ax, ay, bx, by, color=BLUE, width=0.8)
            _end_ticks(canvas, (ax, ay), (bx, by), 3 * u)
            label = f"{value * MM:.0f} mm"
            canvas.text(
                (ax + bx) / 2 - 2.4 * u * len(label), (ay + by) / 2, label, 4 * u, color=BLUE
            )
    # Everything else sits inside the piece (the page is only as large as the piece):
    # positions are taken from the part of the cut outline shown on this page.
    pw, ph = size
    shown = np.array(pts(sheet.cut))
    x0p, x1p = max(float(shown[:, 0].min()), 0.0), min(float(shown[:, 0].max()), pw)
    y0p, y1p = max(float(shown[:, 1].min()), 0.0), min(float(shown[:, 1].max()), ph)
    cx, cy = (x0p + x1p) / 2, (y0p + y1p) / 2
    span_x, span_y = x1p - x0p, y1p - y0p
    title = tpage.title
    big = min(14.0 * u, 0.6 * span_x / max(len(title), 1) / 0.62)
    canvas.text(cx - 0.31 * big * len(title), cy + 2 * u, title, size=big, bold=True, color=GREY)
    w, h = sheet.finished_size
    info = [
        f"CUT {sheet.cut_count} - {sheet.fabric}" if sheet.cut_count else "MARK ONLY (cut 0)",
        " - ".join(f"{n} {v * MM:.0f}" for n, v in dimensions(sheet)) + " mm finished",
    ]
    for j, text in enumerate(info):
        canvas.text(cx - 1.25 * u * len(text), cy - 5 * u - 5 * u * j, text, size=4 * u)
    # Warp arrow (UP the piece), in the piece's own direction.
    lo, hi = sheet.finished.min(axis=0), sheet.finished.max(axis=0)
    mid_x = float(lo[0] + hi[0]) / 2 + 0.15 * float(hi[0] - lo[0])
    gx, gy = p(mid_x, float(lo[1]) + 0.40 * float(hi[1] - lo[1]))
    gx2, gy2 = p(mid_x, float(lo[1]) + 0.60 * float(hi[1] - lo[1]))
    canvas.line(gx, gy, gx2, gy2, width=1.0)
    ux, uy = gx2 - gx, gy2 - gy
    n = math.hypot(ux, uy) or 1.0
    ux, uy = ux / n, uy / n
    a, b = 5 * u, 3 * u
    canvas.line(gx2, gy2, gx2 - a * ux + b * uy, gy2 - a * uy - b * ux, width=1.0)
    canvas.line(gx2, gy2, gx2 - a * ux - b * uy, gy2 - a * uy + b * ux, width=1.0)
    canvas.text(gx2 + 3 * u, gy2 + 2 * u, "UP / warp", size=3.5 * u)
    if frame is not None:
        x0p, y0p, x1p, y1p = frame
        cx, cy = (x0p + x1p) / 2, (y0p + y1p) / 2
        span_x, span_y = x1p - x0p, y1p - y0p
    # Header (generated from the sheet data), notes and legend near the top of the piece.
    head = sheet.header() + (f"  [band {band + 1} of {bands}]" if bands > 1 else "")
    top = y1p - 0.12 * span_y
    hs = min(4 * u, 0.8 * span_x / max(len(head), 1) / 0.55)
    canvas.text(cx - 0.27 * hs * len(head), top, head, size=hs, bold=True)
    # Panel colours (ADR-0055): a swatch per colour, then the colours in words.
    line = tpage.colour_line()
    shift = 0
    if line:
        canvas.comment(f"COLOURS {line}")
        swatches = [c for c, _w in tpage.colours() if c]
        cs = min(3.5 * u, 0.8 * span_x / max(len(line) + 3 * len(swatches), 1) / 0.52)
        width = 0.26 * cs * len(line) + 1.6 * cs * len(swatches)
        x = cx - width / 2
        y = top - (hs + 1.4 * cs)
        for swatch in swatches:
            canvas.rect(x, y - 0.2 * cs, 1.2 * cs, 1.2 * cs, fill=colour_rgb(swatch), stroke=BLACK)
            x += 1.6 * cs
        canvas.text(x, y, line, size=cs, bold=True)
        shift = 1
    notes = [*tpage.notes, *sheet.notes][: MAX_NOTES - shift]
    lowest = top
    for j, note in enumerate(notes):
        ns = min(3 * u, 0.8 * span_x / max(len(note), 1) / 0.52)
        lowest = top - (hs + 1.2 * ns) * (j + 1 + shift)
        canvas.text(cx - 0.26 * ns * len(note), lowest, note, ns, color=GREY)
    # The legend names every line by its pattern (it reads in black and white).
    legend: list[tuple[str, RGB, Sequence[float] | None, float, str | None]] = [
        ("CUT LINE (solid) - cut here", BLACK, None, 1.0, None),
        ("SEW LINE (dotted) - finished outline", GREY, SEW_DASH, 0.7, None),
    ]
    for k, ov in enumerate(styled):
        dash, symbol = FEATURE_STYLES[k % len(FEATURE_STYLES)]
        what = ov.label.upper() if ov.label else "MARKS"
        legend.append((f"{what} - its line and numbered marks", RED, dash, 1.1, symbol))
    if any(ov.hole_cuts or ov.holes for ov in styled):
        legend.append(
            ("FEED HOLE - solid circle: cut; patterned: finished edge", BLACK, None, 0.8, None)
        )
    if any(ov.trims for ov in styled):
        legend.append(("TRIM LINE (heavy dash-dot) - trim to here", BLACK, TRIM_DASH, 1.6, None))
    legend.append(("DIMENSION (end ticks) - finished size, mm", BLUE, None, 0.8, "ticks"))
    lx = cx - 0.30 * span_x
    # Below the notes (many notes push the legend down).
    first = min(top - 20 * u, lowest - 5 * u)
    for j, (text, colour, line_dash, width, key) in enumerate(legend):
        y = first - 4 * u * j
        a, b = (lx, y + u), (lx + 14 * u, y + u)
        canvas.polygon([a, b], stroke=colour, width=width, dash=line_dash, closed=False)
        if key == "ticks":
            _end_ticks(canvas, a, b, 2 * u, colour)
        elif key is not None:
            _symbol(canvas, key, lx + 7 * u, y + u, 1.8 * u)
        canvas.text(lx + 16 * u, y, text, size=3 * u, color=BLACK if colour == RED else colour)
    # Calibration lines across and along the page, inside the piece; their labels come
    # from the lengths that draw them.
    across, tick = calibration(0.4 * span_x / PT_PER_M)
    ax0, ay0 = cx - across * PT_PER_M / 2, y0p + 0.22 * span_y
    canvas.comment(f"CAL {across * MM:.0f} {tick * MM:.0f}")
    canvas.line(ax0, ay0, ax0 + across * PT_PER_M, ay0, width=1.0)
    for j in range(int(round(across / tick)) + 1):
        xt = ax0 + j * tick * PT_PER_M
        canvas.line(xt, ay0, xt, ay0 + 3 * u, width=0.6)
    canvas.text(ax0, ay0 - 4 * u, calibration_label(across, tick), size=3 * u)
    along, vtick = calibration(0.4 * span_y / PT_PER_M)
    vx, vy = cx - 0.22 * span_x, cy - along * PT_PER_M / 2
    canvas.comment(f"CALV {along * MM:.0f} {vtick * MM:.0f}")
    canvas.line(vx, vy, vx, vy + along * PT_PER_M, width=1.0)
    for j in range(int(round(along / vtick)) + 1):
        yt = vy + j * vtick * PT_PER_M
        canvas.line(vx, yt, vx + 3 * u, yt, width=0.6)
    canvas.text(vx + 4 * u, vy - 4 * u, "along: " + calibration_label(along, vtick), size=3 * u)


# Nested sheets (ADR-0082; on a scale model's paper, ADR-0085)

#: File-name suffix of a pack's nested sheets (after the design slug).
NESTED_SUFFIX = "nested-roll.pdf"
#: File-name suffix of a scale model's nested sheets of paper (ADR-0085).
NESTED_PAPER_SUFFIX = "nested-paper.pdf"
#: Most skyline columns across a nested sheet of paper: a small page gets columns finer
#: than :data:`envelopelab.export.nesting.NEST_COLUMN` (source: assumed; about 1 mm on
#: US Letter).
PAPER_COLUMNS = 200


def nested_file_name(name: str, model: ScaleModel | None = None) -> str:
    """The nested sheets' file name of a design (or a scale model's design) called
    ``name``."""
    return f"{slug(name)}-{NESTED_SUFFIX if model is None else NESTED_PAPER_SUFFIX}"


def _paper_footer_text(model: ScaleModel, k: int, count: int, pieces: int) -> str:
    """The footer of nested sheet ``k`` of ``count`` of a scale model."""
    return (
        f"NESTED SHEET {k} OF {count} - {pieces} pieces - SCALE MODEL {model.label()} - "
        f"{model.paper.name} - print at 100 % (actual size), check the calibration lines; "
        "cut the templates apart on their cut lines"
    )


def _roll_footer_text(k: int, count: int, pieces: int, width: float, length: float) -> str:
    """The footer of nested roll sheet ``k`` of ``count``, ``width`` x ``length`` m."""
    return (
        f"NESTED SHEET {k} OF {count} - {pieces} pieces at 1:1 - the full "
        f"{width * 1000:.0f} mm roll across, {length * 1000:.0f} mm along - print at 100 %, "
        "page width across the roll, do not rotate; check the calibration lines, then cut "
        "the templates apart on their cut lines"
    )


@dataclass(frozen=True)
class _SheetFrame:
    """What every nested sheet carries besides its pieces (ADR-0085, ADR-0086), pt from
    the page's lower-left corner: in a band above the bottom edge the footer, the label
    of the calibration line along the page, and the calibration line across with its
    label; the line along rises from the band's left end. One pair of calibration lines
    serves every piece on the sheet (all are printed at one scale). On the roll the
    footer is drawn over the double arrow across the roll (:func:`_draw_footer`)."""

    size: float  # footer text size, pt
    lines: tuple[str, ...]  # footer laid out for the longest footer
    across: tuple[float, float]  # calibration line across: length, tick, m
    along: tuple[float, float]  # calibration line along: length, tick, m
    footer_y: float  # baseline row of the footer's lowest line, pt (on paper)
    along_label_y: float
    cal_y: float  # the across line's block (label under the line)
    band_top: float
    left: float  # x of both lines' start, pt
    roll: bool  # a roll sheet: the footer with the roll's arrow

    @property
    def bottom(self) -> float:
        """Height kept clear of pieces at the bottom of the sheet, m."""
        return self.band_top / PT_PER_M

    @property
    def reserved(self) -> tuple[float, float, float]:
        """The strip of the line along the page, ``(x0, x1, top)`` m
        (:func:`envelopelab.export.nesting.nest`)."""
        x0 = self.left / PT_PER_M
        top = (self.band_top + 4.0) / PT_PER_M + self.along[0]
        return (x0, x0 + 6.0 / PT_PER_M, top)


def _sheet_frame(
    width: float, length: float, margin: float, footer: str, roll: bool = False
) -> _SheetFrame | None:
    """The frame of a nested sheet ``width`` m across and up to ``length`` m long, inside
    ``margin`` (m), for a footer no longer than ``footer`` (None: no room for it inside
    the margins). ``roll``: a roll sheet, its footer over the arrow across the roll."""
    from envelopelab.export.build_pack import calibration_label
    from envelopelab.export.page_layout import MIN_TEXT_PT, line_height
    from envelopelab.report.pdf import text_width

    m = margin * PT_PER_M
    room = width * PT_PER_M - 2 * m
    s = MIN_TEXT_PT
    if roll:
        lines, size = _footer_lines(footer, width * PT_PER_M - 18.0)
        footer_y = 0.0
        along_label_y = 6.0 + 9.0 + 4.0 + 1.25 * size * len(lines) + 2.0
    else:
        lines, size = _footer_lines(footer, room)
        footer_y = max(4.0, 0.4 * m)
        along_label_y = footer_y + 1.25 * size * len(lines) + 2.0
    across = calibration(width - 2 * margin)
    cal_y = along_label_y + line_height(s) + 2.0
    band_top = cal_y + line_height(s) + 2.0 + 3.0 + 4.0
    along = calibration(length - band_top / PT_PER_M - margin - 4.0 / PT_PER_M)
    label = calibration_label(*across)
    vlabel = _along_label(*along)
    if (
        across[0] > width - 2 * margin
        or band_top / PT_PER_M + 4.0 / PT_PER_M + along[0] > length - margin
        or max(text_width(label, s), text_width(vlabel, s)) > room
    ):
        return None
    return _SheetFrame(
        size, tuple(lines), across, along, footer_y, along_label_y, cal_y, band_top, m, roll
    )


def _paper_frame(model: ScaleModel, width: float, length: float) -> _SheetFrame | None:
    """The frame of a nested sheet of a ``model``'s paper (:func:`_sheet_frame`)."""
    return _sheet_frame(width, length, model.margin, _paper_footer_text(model, 999, 999, 999))


def _roll_frame(width: float, length: float, margin: float) -> _SheetFrame | None:
    """The frame of a nested roll sheet ``width`` m across, up to ``length`` m long."""
    return _sheet_frame(
        width, length, margin, _roll_footer_text(999, 999, 999, 9.999, 99.999), roll=True
    )


def _along_label(length: float, tick: float) -> str:
    """Label of a nested sheet's calibration line along the page (m)."""
    from envelopelab.export.build_pack import calibration_label

    return f"along: {calibration_label(length, tick)} (the line up the left side)"


def _draw_sheet_frame(
    canvas: PdfCanvas, frame: _SheetFrame, width: float, text: str, colour: RGB = BLUE
) -> None:
    """Draw ``frame`` on a nested sheet ``width`` m across, with the footer ``text``
    (after ``%FOOTER``, so the QA reads it as the sheet's own text) in ``colour``."""
    from envelopelab.export.build_pack import MM, calibration_label
    from envelopelab.export.page_layout import MIN_TEXT_PT, wrap
    from envelopelab.export.piece_art import Recorder, _draw_cal

    m = frame.left
    # At the size laid out for the longest footer, so it fits the band kept for it.
    if frame.roll:
        page = width * PT_PER_M
        _draw_footer(canvas, page, wrap(text, frame.size, False, page - 18.0), frame.size, colour)
    else:
        canvas.comment("FOOTER")
        lines = list(wrap(text, frame.size, False, width * PT_PER_M - 2 * m))
        for j, line in enumerate(reversed(lines)):
            y = frame.footer_y + j * 1.25 * frame.size + 0.21 * frame.size
            canvas.text(m, y, line, size=frame.size, color=colour)
    s = MIN_TEXT_PT
    rec = Recorder()
    _draw_cal(rec, m, frame.cal_y, *frame.across, calibration_label(*frame.across), s, 1.0, MM)
    length, tick = frame.along
    vlabel = _along_label(length, tick)
    rec.comment(f"CALV {length * MM:.0f} {tick * MM:.0f}")
    y0 = frame.band_top + 4.0
    rec.line(m, y0, m, y0 + length * PT_PER_M, width=1.0)
    for j in range(int(round(length / tick)) + 1):
        yt = y0 + j * tick * PT_PER_M
        rec.line(m, yt, m + 3.0, yt, width=0.6)
    rec.text(m, frame.along_label_y + 0.21 * s, vlabel, s)
    rec.replay(canvas, 0.0, 0.0)


def nest_templates(
    files: Sequence[TemplateFile],
    roll_width: float,
    settings: NestSettings | None = None,
    model: ScaleModel | None = None,
    progress: Callable[[str, float], None] | None = None,
) -> NestLayout:
    """Nest every template page's piece on shared sheets
    (:func:`envelopelab.export.nesting.nest`); each piece is keyed by its template file.
    A piece's footprint is its cut outline and, at a turn where some of its labels do not
    fit inside it, its label block (:func:`envelopelab.export.piece_art.piece_art`). The
    pieces draw no calibration lines: every sheet has one pair for all of them, in a band
    above its footer and up its left side, kept clear of pieces (ADR-0086).

    Full size, the sheets are as wide as the roll and up to ``settings.max_length`` long.
    For a scale ``model`` (pieces already at model size) they are sheets of its paper,
    every piece and label block inside its margin (ADR-0085): a fixed size gives pages
    exactly the paper's size, portrait or landscape, whichever leaves fewer pieces out
    and then needs fewer sheets; a print size with only a width gives pages that wide,
    as long as their pieces need and at most ``settings.max_length``.

    Parameters
    ----------
    files : sequence of TemplateFile
        The pack's template files (one page each, :func:`template_files`).
    roll_width : float
        Print roll width, m (unused for a scale model).
    settings : NestSettings, optional
        Gap and longest sheet.
    model : ScaleModel, optional
        Nest on the model's paper instead of the roll.
    progress : callable, optional
        ``progress(text, done)`` (done 0 to 1), called as each piece is laid out to be
        nested (:data:`envelopelab.export.build_pack.Progress`).
    """
    from envelopelab.export.nesting import NEST_COLUMN, NestSettings, nest
    from envelopelab.export.piece_art import piece_art

    settings = settings or NestSettings()
    pages = {t.name: t.pages[0] for t in files}
    pieces = [(t.name, t.pages[0].sheet.cut) for t in files]

    seen: dict[str, int] = {}
    tries = 1 if model is None or model.paper.height is None else 2

    def extra_for(width: float, calibrate: bool) -> Callable[[str, float], list[FloatArray]]:
        def extra(name: str, angle: float) -> list[FloatArray]:
            if progress is not None and f"{width}:{name}" not in seen:
                seen[f"{width}:{name}"] = len(seen)
                done = len(seen) / (len(pieces) * tries)
                progress(f"Nesting: laying out piece {name}", min(done, 1.0))
            band = piece_art(pages[name], angle, width, calibrate).band_outline()
            return [] if band is None else [band]

        return extra

    if model is None:
        frame = _roll_frame(roll_width, settings.max_length, MARGIN)
        if frame is None:
            raise ValueError("the roll has no room for a nested sheet's calibration lines")
        return nest(
            pieces,
            roll_width,
            settings,
            extra=extra_for(roll_width, False),
            bottom=frame.bottom,
            reserved=[frame.reserved],
        )
    paper = model.paper
    sizes = (
        [(paper.width, None)]
        if paper.height is None
        else [(paper.width, paper.height), (paper.height, paper.width)]
    )
    best: tuple[tuple[int, int, int], NestLayout] | None = None
    for k, (width, height) in enumerate(sizes):
        if k and height == width:
            break
        length = settings.max_length if height is None else height
        frame = _paper_frame(model, width, length)
        if frame is None:
            continue
        column = min(NEST_COLUMN, (width - 2 * model.margin) / PAPER_COLUMNS)
        lay = nest(
            pieces,
            width,
            NestSettings(settings.gap, length),
            column,
            extra_for(width, False),
            margin=model.margin,
            stock="paper",
            bottom=frame.bottom,
            reserved=[frame.reserved],
        )
        if height is not None:  # a sheet of paper is its whole size, however full
            lay = replace(lay, sheets=tuple(replace(s, length=height) for s in lay.sheets))
        key = (len(lay.not_nested), len(lay.sheets), k)
        if best is None or key < best[0]:
            best = (key, lay)
    if best is None:
        raise ValueError("the paper has no room inside its margins")
    return best[1]


def write_nested_pdf(
    files: Sequence[TemplateFile],
    layout: NestLayout,
    path: str | Path,
    model: ScaleModel | None = None,
) -> list[dict[str, object]]:
    """Write the nested sheets of ``layout`` as one PDF, a page per sheet.

    Full size, every page is exactly as wide as the roll (across it) and as long as its
    pieces need (along it); for a scale ``model`` every page is a sheet of its paper
    (:func:`nest_templates`, ADR-0085). Each piece is drawn as on its own roll page
    (:func:`envelopelab.export.piece_art.piece_art`: outlines, marks, header, colours,
    warp arrow, legend, every label inside the piece or its label block) but without
    calibration lines, turned and placed as the layout says; after ``%FOOTER`` every
    page has its one pair of calibration lines (``%CAL``, ``%CALV``) and its footer
    (ADR-0086). The page stream carries ``%NEST <k>
    <n> <pieces>`` and, before each piece, ``%PLACE <template> <sheet> <turn>
    <markings>`` (and ``%LABELS x0 y0 x1 y1`` for a label block) for
    :mod:`envelopelab.export.qa`.

    Parameters
    ----------
    files : sequence of TemplateFile
        The template files the layout was made from.
    layout : NestLayout
        The nesting (:func:`nest_templates`).
    path : str or Path
        Output file.
    model : ScaleModel, optional
        The scale model the layout was nested for (its paper's footer).

    Returns
    -------
    list of dict
        Per page: its size (``across_roll_mm`` and ``along_roll_mm``; a scale model's
        ``page_width_mm`` and ``page_height_mm``) and ``placements`` (``template``,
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
            art = piece_art(tpage, placed.angle, layout.roll_width, calibrate=False)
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
        if model is None:
            written.append(
                {
                    "across_roll_mm": round(nested.width * 1000.0, 1),
                    "along_roll_mm": round(nested.length * 1000.0, 1),
                    "placements": records,
                }
            )
            frame = _roll_frame(nested.width, layout.settings.max_length, layout.margin)
            assert frame is not None  # the layout was made with it
            text = _roll_footer_text(k, count, len(records), nested.width, nested.length)
            _draw_sheet_frame(canvas, frame, nested.width, text)
        else:
            written.append(
                {
                    "page_width_mm": round(nested.width * 1000.0, 1),
                    "page_height_mm": round(nested.length * 1000.0, 1),
                    "placements": records,
                }
            )
            frame = _paper_frame(model, nested.width, layout.settings.max_length)
            assert frame is not None  # the layout was made with it
            text = _paper_footer_text(model, k, count, len(records))
            _draw_sheet_frame(canvas, frame, nested.width, text)
    assert canvas is not None
    canvas.save(path)
    return written


def describe_nesting(
    files: Sequence[TemplateFile], nested: NestLayout, model: ScaleModel | None = None
) -> str:
    """The nested sheets in one line: pieces, sheets and (full size) roll used, against one
    page each; for a scale ``model``, sheets of its paper against one sheet (or more,
    tiled) per piece."""
    placed = [p.name for s in nested.sheets for p in s.placements]
    if model is None:
        alone = {t.name: page_size(t.pages[0], nested.roll_width)[1] for t in files}
        text = (
            f"{len(placed)} template pieces nested on {len(nested.sheets)} roll-wide sheets, "
            f"{nested.length * 1000:.0f} mm of roll (one page each: {len(placed)} sheets, "
            f"{sum(alone[n] for n in placed) * 1000:.0f} mm)"
        )
    else:
        text = (
            f"{len(placed)} template pieces nested on {len(nested.sheets)} sheets of "
            f"{model.paper.name} at {model.label()} (one page each: {len(placed)} sheets)"
        )
    if nested.not_nested:
        text += f"; {len(nested.not_nested)} printed from their own template only"
    return text
