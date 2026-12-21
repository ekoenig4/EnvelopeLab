"""Pages longer than the 200 in (14 400 unit) PDF page limit (ADR-0088)."""

from __future__ import annotations

import re
import zlib
from pathlib import Path

import pytest

from envelopelab.export.qa import _page_boxes
from envelopelab.report.pdf import PDF_MAX_UNITS, PdfCanvas

PT_PER_M = 72.0 / 0.0254


def test_a_page_longer_than_the_pdf_limit_uses_a_larger_user_unit(tmp_path: Path) -> None:
    long = (1.5 * PT_PER_M, 50.0 * PT_PER_M)  # a 50 m page
    canvas = PdfCanvas((600.0, 800.0))
    canvas.line(0.0, 0.0, 100.0, 0.0)
    canvas.new_page(long)
    canvas.line(10.0, 20.0, 10.0, long[1] - 20.0)
    path = canvas.save(tmp_path / "long.pdf")
    data = path.read_bytes()
    assert data.startswith(b"%PDF-1.6")  # /UserUnit is PDF 1.6
    boxes = [
        (float(m[1]), float(m[2]), m[3])
        for m in re.finditer(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]( /UserUnit [\d.]+)?", data)
    ]
    assert boxes[0][2] is None  # a page within the limit is unchanged
    width, height, unit = boxes[1]
    assert unit is not None and max(width, height) <= PDF_MAX_UNITS
    scale = float(unit.split()[-1])
    assert height * scale == pytest.approx(long[1], abs=0.1 * scale)
    # The QA reads the page's real size, and its content in pt as drawn.
    pages = _page_boxes(path)
    assert pages[1][1] == pytest.approx(long[1], abs=0.1 * scale)
    assert "10.00 20.00 m" in pages[1][2]
    assert f"{1 / scale:.10g} 0 0 {1 / scale:.10g} 0 0 cm" in pages[1][2]


def test_short_pages_are_byte_identical_pdf_14() -> None:
    canvas = PdfCanvas((600.0, 800.0))
    canvas.line(0.0, 0.0, 100.0, 0.0)
    data = canvas.to_bytes()
    assert data.startswith(b"%PDF-1.4") and b"/UserUnit" not in data
    body = re.search(rb"stream\n(.*)\nendstream", data, re.S)
    assert body is not None and b" cm" not in zlib.decompress(body.group(1))
