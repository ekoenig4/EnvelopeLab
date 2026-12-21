"""How much a build pack takes to print, with and without its nested sheets.

Read from the pack's index (``cad/index.json``), so it describes exactly what was
written: the pages of the per-piece templates in ``print/`` (every tile of a piece split
across sheets of a scale model's paper, ADR-0073, counted), and, when the pack was
exported with nesting (ADR-0082, ADR-0085), the pages of the nested file plus the pages
of the templates that could not be nested and still print from ``print/``. Full size it
also adds up the roll each way uses, along the roll.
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
        Full size: roll the nested sheets and the left-out templates use, mm.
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
        Pieces split across several sheets of a model's paper.
    length_mm : float or None
        Full size: the roll those pages use, mm (None for a scale model).
    paper : str or None
        A scale model's paper and scale, e.g. ``US Letter (8.5 x 11 in) at 1:3``.
    nested : NestedPrint or None
        The nested sheets (None: exported without nesting).
    """

    pieces: int
    pages: int
    split: int
    length_mm: float | None
    paper: str | None
    nested: NestedPrint | None

    @property
    def saved(self) -> int:
        """Pages saved by printing the nested file instead (0 without nesting)."""
        return 0 if self.nested is None else self.pages - self.nested.pages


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
    full = model is None
    pages = {str(t["file"]): _pages(t) for t in templates}

    def along(file: str) -> float:
        return sum(float(p.get("along_roll_mm", 0.0)) for p in pages[file])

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
            (
                sum(float(s.get("along_roll_mm", 0.0)) for s in sheets) + sum(along(f) for f in out)
                if full
                else None
            ),
        )
    paper = None
    if model is not None:
        name = (record or {}).get("paper") or model.get("paper") or "paper"
        if isinstance(name, Mapping):
            name = name.get("name", "paper")
        paper = f"{name} at {model.get('scale', '')}".strip()
    return PrintSummary(
        len(templates),
        sum(len(p) for p in pages.values()),
        split,
        sum(along(f) for f in pages) if full else None,
        paper,
        nested,
    )


def _n(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _m(length_mm: float | None) -> str:
    return "" if length_mm is None else f", {length_mm / 1000:.1f} m of roll"


def describe_printing(summary: PrintSummary) -> list[str]:
    """The print summary as short lines for the builder (pages, and the saving from
    nesting with where the nested file is and why pieces were left out)."""
    what = "sheets" if summary.paper else "pages"
    on = f" of {summary.paper}" if summary.paper else ""
    split = f", {summary.split} split across several sheets" if summary.split else ""
    lines = [
        f"Templates in print/: {summary.pages} {what}{on} for {_n(summary.pieces, 'piece')}"
        f"{split}{_m(summary.length_mm)}."
    ]
    nested = summary.nested
    if nested is None:
        return lines
    if nested.file is None or not nested.sheets:
        lines.append("Nesting: no piece is small enough to share a sheet; print from print/.")
    else:
        lines.append(
            f"Nested: {nested.file} (in the pack folder, not in print/) holds "
            f"{_n(nested.pieces, 'piece')} on {_n(nested.sheets, 'sheet')}."
        )
    if nested.left_out:
        why = "; ".join(f"{count} {reason}" for reason, count in nested.reasons)
        lines.append(
            f"{_n(nested.left_out, 'piece')} could not be nested ({why}): print "
            f"{'them' if nested.left_out > 1 else 'it'} from print/ "
            f"({nested.left_out_pages} {what})."
        )
    if nested.sheets:
        saved = summary.saved
        gain = f"saves {saved} {what}" if saved > 0 else "saves none"
        if summary.length_mm is not None and nested.length_mm is not None:
            gain += f" and {(summary.length_mm - nested.length_mm) / 1000:.1f} m of roll"
        lines.append(
            f"With nesting: {nested.pages} {what}{_m(nested.length_mm)} instead of "
            f"{summary.pages}{_m(summary.length_mm)} - {gain}."
        )
    if summary.paper and nested.left_out > nested.pieces:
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
