"""How much a build pack takes to print, with and without its nested sheets.

Read from the pack's index (``cad/index.json``), so it describes exactly what was
written: the pages of the per-piece templates in ``print/`` (every tile of a piece split
across sheets of a scale model's paper, ADR-0073, or along its length over pages no
longer than the longest page, ADR-0087, counted), and, when the pack was
exported with nesting (ADR-0082, ADR-0085), the pages of the nested file plus the pages
of the templates that could not be nested and still print from ``print/``. Where pages
are as long as they need to be (the roll full size, or a scale model's paper with only a
width), a page count says little: four nested pages up to 5 m long are not four sheets.
There it also adds up the length each way uses, and reports the saving in length first.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "NestedPrint",
    "PrintSummary",
    "describe_printing",
    "pack_print_lines",
    "print_summary",
]


@dataclass(frozen=True)
class NestedPrint:
    """Printing a pack's nested file instead of its templates.

    Attributes
    ----------
    file : str or None
        The nested file, relative to the pack (None: nothing could be nested).
    sheets : int
        Pages of the nested file.
    pieces : int
        Template pieces on them.
    left_out : int
        Templates that could not be nested (printed from ``print/``).
    left_out_pages : int
        Pages of those templates.
    reasons : tuple of (str, int)
        Why templates were left out, and how many for each reason, commonest first.
    length_mm : float or None
        On the roll or width-only paper: the length the nested sheets and the left-out
        templates use, mm.
    """

    file: str | None
    sheets: int
    pieces: int
    left_out: int
    left_out_pages: int
    reasons: tuple[tuple[str, int], ...]
    length_mm: float | None

    @property
    def pages(self) -> int:
        """Pages to print with nesting: the nested file and the left-out templates."""
        return self.sheets + self.left_out_pages


@dataclass(frozen=True)
class PrintSummary:
    """What a build pack takes to print (:func:`print_summary`).

    Attributes
    ----------
    pieces : int
        Template files in ``print/`` (one piece each).
    pages : int
        Their pages: the sheets to print without nesting.
    split : int
        Pieces split across several sheets of a model's paper, or along their length
        over several pages no longer than the longest page (ADR-0087).
    length_mm : float or None
        On the roll or width-only paper: the length those pages use, mm (None on sheets
        of a fixed size).
    paper : str or None
        A scale model's paper and scale, e.g. ``US Letter (8.5 x 11 in) at 1:3``.
    stock : str or None
        What pages of any length are printed on: ``roll`` (full size) or ``paper`` (a
        model's width-only print size); None for sheets of a fixed size.
    nested : NestedPrint or None
        The nested sheets (None: exported without nesting).
    long_pages : int
        Pages, templates and nested sheets, longer than :data:`PDF_LIMIT_MM` either way:
        written with a larger PDF user unit (ADR-0088) that some readers ignore.
    """

    pieces: int
    pages: int
    split: int
    length_mm: float | None
    paper: str | None
    nested: NestedPrint | None
    stock: str | None = None
    long_pages: int = 0

    @property
    def saved(self) -> int:
        """Pages saved by printing the nested file instead (0 without nesting)."""
        return 0 if self.nested is None else self.pages - self.nested.pages


#: The 200 in page side every PDF reader shows, mm (ISO 32000-1:2008, Annex C.2; source:
#: datasheet); a longer page needs one that honours ``/UserUnit`` (ADR-0088).
PDF_LIMIT_MM = 5080.0
#: Page-size keys of the index's page records, mm.
_SIZE_KEYS = ("along_roll_mm", "across_roll_mm", "page_width_mm", "page_height_mm")


def _long(page: Mapping[str, Any]) -> bool:
    return any(float(page.get(k) or 0.0) > PDF_LIMIT_MM + 0.05 for k in _SIZE_KEYS)


def _pages(template: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    pages = template.get("pages") or [{}]
    return list(pages)


def print_summary(index: Mapping[str, Any]) -> PrintSummary:
    """Pages (and, full size, roll) a pack takes to print, from its index.

    Parameters
    ----------
    index : mapping
        The pack's ``cad/index.json``, parsed.

    Returns
    -------
    PrintSummary
        The per-piece templates, and the nested sheets when the pack has them.
    """
    templates = list(index.get("templates", []))
    model = index.get("scale_model")
    stock = "roll" if model is None else None
    if model is not None and "paper_height_mm" in model and model["paper_height_mm"] is None:
        stock = "paper"  # a width-only print size: pages as long as they need
    key = "along_roll_mm" if model is None else "page_height_mm"
    pages = {str(t["file"]): _pages(t) for t in templates}

    def length(records: Sequence[Mapping[str, Any]]) -> float:
        return sum(float(p.get(key, 0.0)) for p in records)

    def along(file: str) -> float:
        return length(pages[file])

    split = sum(1 for p in pages.values() if len(p) > 1 and p[0].get("tiles", 1) > 1)
    nested = None
    record = index.get("nested")
    if record:
        out = [str(n["template"]) for n in record.get("not_nested", []) if n["template"] in pages]
        counts: dict[str, int] = {}
        for n in record.get("not_nested", []):
            counts[str(n["reason"])] = counts.get(str(n["reason"]), 0) + 1
        sheets = list(record.get("pages", []))
        nested = NestedPrint(
            record.get("file"),
            len(sheets),
            sum(len(s.get("placements", [])) for s in sheets),
            len(out),
            sum(len(pages[f]) for f in out),
            tuple(sorted(counts.items(), key=lambda item: -item[1])),
            length(sheets) + sum(along(f) for f in out) if stock else None,
        )
    paper = None
    if model is not None:
        name = (record or {}).get("paper") or model.get("paper") or "paper"
        if isinstance(name, Mapping):
            name = name.get("name", "paper")
        scale = model.get("scale", "")
        paper = f"{name}; {scale}" if stock else f"{name} at {scale}"
    every = [p for records in pages.values() for p in records]
    every += list((record or {}).get("pages", []))
    return PrintSummary(
        len(templates),
        sum(len(p) for p in pages.values()),
        split,
        sum(along(f) for f in pages) if stock else None,
        paper,
        nested,
        stock,
        sum(1 for p in every if _long(p)),
    )


def _n(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _metres(length_mm: float) -> str:
    return f"{length_mm / 1000:.1f} m"


def describe_printing(summary: PrintSummary) -> list[str]:
    """The print summary as short lines for the builder (pages, and the saving from
    nesting with where the nested file is and why pieces were left out). On the roll or
    width-only paper the pages are of any length, so the length is given with them and
    the saving is reported as length first. Pages longer than 200 in get a warning
    (ADR-0088)."""
    lines = _describe(summary)
    if summary.long_pages:
        lines.append(
            f"{_n(summary.long_pages, 'page')} longer than 5.08 m (200 in) "
            f"{'use' if summary.long_pages > 1 else 'uses'} the PDF 1.6 page unit "
            "(UserUnit): print from a reader that honours it, such as Adobe Acrobat. "
            "Some viewers ignore it and show such a page shorter; check the calibration "
            "lines before cutting."
        )
    return lines


def _describe(summary: PrintSummary) -> list[str]:
    stock = summary.stock
    what = "sheets" if stock is None else "pages"
    on = f" of {summary.paper}" if summary.paper else ""

    def amount(pages: int, length_mm: float | None) -> str:
        if stock is None or length_mm is None:
            return f"{pages} {what}"
        return f"{_n(pages, 'page')}, {_metres(length_mm)} of {stock} in all"

    split = f", {summary.split} split across several sheets" if summary.split else ""
    if stock is None:
        first = f"{summary.pages} {what}{on} for {_n(summary.pieces, 'piece')}{split}"
    else:
        paper = f" ({summary.paper})" if summary.paper else ""
        along = f", {summary.split} split over several pages" if summary.split else ""
        first = (
            f"{_n(summary.pieces, 'piece')} on {amount(summary.pages, summary.length_mm)}"
            f"{paper}{along}"
        )
    lines = [f"Templates in print/: {first}."]
    nested = summary.nested
    if nested is None:
        return lines
    if nested.file is None or not nested.sheets:
        lines.append("Nesting: no piece is small enough to share a sheet; print from print/.")
    else:
        lines.append(
            f"Nested: {nested.file} (in the pack folder, not in print/) holds "
            f"{_n(nested.pieces, 'piece')} on {_n(nested.sheets, 'page' if stock else 'sheet')}."
        )
    if nested.left_out:
        why = "; ".join(f"{count} {reason}" for reason, count in nested.reasons)
        lines.append(
            f"{_n(nested.left_out, 'piece')} could not be nested ({why}): print "
            f"{'them' if nested.left_out > 1 else 'it'} from print/ "
            f"({nested.left_out_pages} {what})."
        )
    if nested.sheets:
        if stock is not None and summary.length_mm is not None and nested.length_mm is not None:
            less = summary.length_mm - nested.length_mm
            fewer = summary.saved
            count = (
                f"{fewer} fewer pages"
                if fewer > 0
                else ("as many pages" if fewer == 0 else f"{-fewer} more pages")
            )
            gain = (
                f"saves {_metres(less)} of {stock} ({count})"
                if less > 0.05
                else f"saves no {stock} ({count})"
            )
        else:
            gain = f"saves {summary.saved} {what}" if summary.saved > 0 else "saves none"
        instead = (
            f"{summary.pages} {what}"
            if stock is None or summary.length_mm is None
            else f"{_n(summary.pages, 'page')}, {_metres(summary.length_mm)}"
        )
        lines.append(
            f"With nesting: {amount(nested.pages, nested.length_mm)}{',' if stock else ''} "
            f"instead of {instead} - "
            f"{gain}."
        )
    if stock is None and summary.paper and nested.left_out > nested.pieces:
        lines.append(
            "Most pieces are larger than one sheet: a larger paper or a smaller scale "
            "(a larger n) lets more of them share sheets."
        )
    return lines


def pack_print_lines(index_path: str | Path) -> list[str]:
    """:func:`describe_printing` of the pack whose index is ``index_path``
    (``cad/index.json``)."""
    index = json.loads(Path(index_path).read_text(encoding="utf-8"))
    return describe_printing(print_summary(index))
