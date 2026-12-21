"""Minimal vector PDF writer for reports (text, lines, filled polygons).

Writes PDF 1.4 with the standard Helvetica fonts (no embedding) and FlateDecode page
streams (``zlib`` from the standard library), so reports need no extra dependency. A page
longer than :data:`PDF_MAX_UNITS` either way is written with a larger user unit
(``/UserUnit``, PDF 1.6; the file is then PDF 1.6): its media box is divided by the unit
and its content scaled to match, so it prints at its full size (ADR-0088). Only
what the Reality Check report uses is supported: pages of a fixed size, text lines,
filled and stroked polygons and rectangles in RGB. Coordinates are points (1/72 in) with
the origin at the bottom left of the page.

Reference: Adobe, *PDF Reference*, 6th ed. (version 1.7), 2006, ch. 3 (file structure),
ch. 4 (graphics), ch. 5 (text, standard 14 fonts).
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Sequence
from pathlib import Path

#: A4 landscape, points.
A4_LANDSCAPE = (842.0, 595.0)
#: Largest page side in default user units (1/72 in), the 200 in page limit of PDF
#: readers (ISO 32000-1:2008, Annex C.2; source: datasheet).
PDF_MAX_UNITS = 14400.0


def user_unit(width: float, height: float) -> int:
    """The user unit (whole multiple of 1/72 in) a page ``width`` x ``height`` pt is
    written in: 1 within :data:`PDF_MAX_UNITS`, else the smallest that brings both sides
    within it (ISO 32000-1:2008, 14.11.2.1, ``UserUnit``)."""
    side = max(width, height)
    return 1 if side <= PDF_MAX_UNITS else math.ceil(side / PDF_MAX_UNITS)


RGB = tuple[float, float, float]


#: Advance widths of the standard Helvetica and Helvetica-Bold fonts for the printable
#: ASCII characters 32 to 126, in 1/1000 em (Adobe Core 14 AFM files, Helvetica.afm and
#: Helvetica-Bold.afm; source: datasheet).
_HELVETICA = (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 "
    "556 556 556 556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 "
    "500 667 556 833 722 778 667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 "
    "556 333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 556 556 333 500 "
    "278 556 500 722 500 500 500 334 260 334 584"
)
_HELVETICA_BOLD = (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 "
    "556 556 556 556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 "
    "556 722 611 833 722 778 667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 "
    "556 333 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 611 611 389 556 "
    "333 611 556 778 556 556 500 389 280 389 584"
)
_WIDTHS = {
    False: [int(w) for w in _HELVETICA.split()],
    True: [int(w) for w in _HELVETICA_BOLD.split()],
}
#: Width of a Latin-1 character outside printable ASCII, 1/1000 em (the widest common
#: accented letter, conservative for the rest; source: datasheet, as above).
_OTHER_WIDTH = 722
#: Glyph extent above and below the baseline, em (Helvetica.afm Ascender 718, Descender
#: -207, rounded up to cover accents and the bold face; source: datasheet).
TEXT_ASCENT = 0.75
TEXT_DESCENT = 0.21


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Width of one line of text in Helvetica (bold: Helvetica-Bold), points.

    Parameters
    ----------
    text : str
        The text, as drawn (Latin-1).
    size : float
        Font size, points.
    bold : bool
        Helvetica-Bold.

    Returns
    -------
    float
        Advance width of the line, points.
    """
    widths = _WIDTHS[bold]
    total = 0
    for ch in text:
        code = ord(ch)
        total += widths[code - 32] if 32 <= code <= 126 else _OTHER_WIDTH
    return total * size / 1000.0


def _escape(text: str) -> str:
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class PdfCanvas:
    """Builds a multi-page PDF document.

    Parameters
    ----------
    size : (float, float)
        Page width and height, points.
    """

    def __init__(self, size: tuple[float, float] = A4_LANDSCAPE) -> None:
        self.width, self.height = size
        self.pages: list[list[str]] = []
        self.sizes: list[tuple[float, float]] = []
        self.new_page()

    def new_page(self, size: tuple[float, float] | None = None) -> None:
        """Start a new page, of ``size`` (points) or the document's default size."""
        self.pages.append([])
        self.sizes.append(size or (self.width, self.height))

    def comment(self, text: str) -> None:
        """Add a comment line to the page's content stream (ignored by viewers)."""
        self._ops.append(f"%{text}")

    def begin_window(
        self, clip: tuple[float, float, float, float], shift: tuple[float, float]
    ) -> None:
        """Draw what follows moved by ``shift`` (points) and clipped to the rectangle
        ``clip`` (x, y, width, height; points, page coordinates), until
        :meth:`end_window`."""
        x, y, w, h = clip
        self._ops.append(
            f"q {x:.2f} {y:.2f} {w:.2f} {h:.2f} re W n 1 0 0 1 {shift[0]:.2f} {shift[1]:.2f} cm"
        )

    def end_window(self) -> None:
        """End the window :meth:`begin_window` started."""
        self._ops.append("Q")

    @property
    def _ops(self) -> list[str]:
        return self.pages[-1]

    def text(
        self,
        x: float,
        y: float,
        text: str,
        size: float = 9.0,
        bold: bool = False,
        color: RGB = (0, 0, 0),
    ) -> None:
        """Draw one line of text with its baseline at ``(x, y)``."""
        font = "F2" if bold else "F1"
        r, g, b = color
        self._ops.append(
            f"BT {r:.3f} {g:.3f} {b:.3f} rg /{font} {size:.2f} Tf {x:.2f} {y:.2f} Td "
            f"({_escape(text)}) Tj ET"
        )

    def polygon(
        self,
        points: Sequence[tuple[float, float]],
        fill: RGB | None = None,
        stroke: RGB | None = None,
        width: float = 0.5,
        dash: Sequence[float] | None = None,
        closed: bool = True,
    ) -> None:
        """Draw a polygon (closed unless ``closed`` is False), filled and/or stroked, with
        an optional dash pattern (on, off, ... lengths; points: ``(6, 3)`` dashes,
        ``(8, 2, 2, 2)`` dash-dot)."""
        if len(points) < 2:
            return
        path = [f"{points[0][0]:.2f} {points[0][1]:.2f} m"]
        path += [f"{x:.2f} {y:.2f} l" for x, y in points[1:]]
        if closed:
            path.append("h")
        ops = []
        if fill is not None:
            ops.append("{:.3f} {:.3f} {:.3f} rg".format(*fill))
        if stroke is not None:
            ops.append("{:.3f} {:.3f} {:.3f} RG {:.2f} w".format(*stroke, width))
        op = "B" if fill is not None and stroke is not None else ("f" if fill is not None else "S")
        if dash is not None:
            pattern = " ".join(f"{d:.2f}" for d in dash)
            self._ops.append(" ".join(["q", f"[{pattern}] 0 d", *ops, *path, op, "Q"]))
            return
        self._ops.append(" ".join(ops + path + [op]))

    def line(
        self, x0: float, y0: float, x1: float, y1: float, color: RGB = (0, 0, 0), width: float = 0.5
    ) -> None:
        """Draw a straight line."""
        self._ops.append(
            "{:.3f} {:.3f} {:.3f} RG {:.2f} w {:.2f} {:.2f} m {:.2f} {:.2f} l S".format(
                *color, width, x0, y0, x1, y1
            )
        )

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: RGB | None = None,
        stroke: RGB | None = None,
    ) -> None:
        """Draw a rectangle."""
        self.polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, stroke)

    def to_bytes(self) -> bytes:
        """The complete PDF file."""
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        font1 = add(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
        )
        font2 = add(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >>"
        )
        pages_id = len(objects) + 1 + 2 * len(self.pages)
        page_ids = []
        version = "1.4"
        for ops, (width, height) in zip(self.pages, self.sizes, strict=True):
            unit = user_unit(width, height)
            extra = ""
            if unit > 1:
                # Drawn in pt as ever, scaled into the larger unit (ADR-0088).
                ops = [f"{1 / unit:.10g} 0 0 {1 / unit:.10g} 0 0 cm", *ops]
                width, height = width / unit, height / unit
                extra = f" /UserUnit {unit}"
                version = "1.6"
            stream = zlib.compress("\n".join(ops).encode("latin-1", errors="replace"))
            content = add(
                f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode()
                + stream
                + b"\nendstream"
            )
            page_ids.append(
                add(
                    (
                        f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {width:.2f} "
                        f"{height:.2f}]{extra} /Resources << /Font << /F1 {font1} 0 R "
                        f"/F2 {font2} 0 R >> "
                        f">> /Contents {content} 0 R >>"
                    ).encode()
                )
            )
        kids = " ".join(f"{p} 0 R" for p in page_ids)
        assert add(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()) == pages_id
        catalog = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
        out = bytearray(f"%PDF-{version}\n".encode() + b"%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for k, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{k} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
        out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\n".encode()
        out += f"startxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)

    def save(self, path: str | Path) -> Path:
        """Write the PDF file."""
        p = Path(path)
        p.write_bytes(self.to_bytes())
        return p
