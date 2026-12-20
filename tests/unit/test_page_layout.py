"""Legible template labels: text measuring, label placement and the QA text checks
(ADR-0083)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from envelopelab.export.build_pack import Sheet
from envelopelab.export.page_layout import (
    MIN_TEXT_PT,
    Placer,
    boxes_overlap,
    interior,
    place_lines,
    polygon_segments,
    segments_hit_box,
    straddle_spot,
    text_box,
    wrap,
)
from envelopelab.export.qa import _check_text, _pdf_pages
from envelopelab.export.templates import TemplateFile, TemplatePage, turn_points, write_template_pdf
from envelopelab.report.pdf import text_width
from envelopelab.solvers.membrane import FloatArray


def _square(side: float) -> FloatArray:
    return np.array([[0.0, 0.0], [side, 0.0], [side, side], [0.0, side]])


def test_text_width_uses_the_helvetica_metrics() -> None:
    # AFM advance widths: H 722, e 556, l 222, o 556 (thousandths of the size).
    assert text_width("Hello", 10.0) == pytest.approx(22.78)
    assert text_width("Hello", 10.0, bold=True) > text_width("Hello", 10.0)
    assert text_width("", 12.0) == 0.0


def test_wrap_breaks_at_spaces_and_keeps_long_words_whole() -> None:
    lines = wrap("cut here and sew there", 10.0, False, 50.0)
    assert len(lines) > 1
    assert " ".join(lines) == "cut here and sew there"
    assert all(text_width(t, 10.0) <= 50.0 for t in lines if " " in t)
    assert wrap("unbreakable", 10.0, False, 5.0) == ["unbreakable"]


def test_interior_of_a_concave_outline_has_two_stretches() -> None:
    u_shape = np.array([[0, 0], [30, 0], [30, 30], [20, 30], [20, 10], [10, 10], [10, 30], [0, 30]])
    assert interior(u_shape.astype(float), 20.0) == [(0.0, 10.0), (20.0, 30.0)]
    assert interior(u_shape.astype(float), 5.0) == [(0.0, 30.0)]
    assert interior(u_shape.astype(float), 40.0) == []


def test_segments_hit_box_only_when_they_pass_through() -> None:
    box = (0.0, 0.0, 10.0, 10.0)
    segs = np.array(
        [
            [[-5.0, 5.0], [15.0, 5.0]],  # straight through
            [[-5.0, 12.0], [15.0, 12.0]],  # above it
            [[10.0, -5.0], [10.0, 15.0]],  # along its edge: does not enter
            [[-5.0, -4.0], [4.0, 5.0]],  # clips the corner
        ]
    )
    assert segments_hit_box(segs, box).tolist() == [True, False, False, True]
    assert boxes_overlap(box, (9.0, 9.0, 20.0, 20.0))
    assert not boxes_overlap(box, (11.0, 0.0, 20.0, 10.0))


def test_placer_keeps_labels_inside_the_piece_and_off_each_other() -> None:
    placer = Placer(_square(200.0))
    placer.add_lines(np.array([[[100.0, 0.0], [100.0, 200.0]]]))  # a line down the middle
    boxes = []
    for k in range(6):
        got = place_lines(placer, [f"label {k}"], 10.0, False, (100.0, 100.0))
        assert got is not None
        boxes.append(got[1])
    for i, a in enumerate(boxes):
        assert 0.0 <= a[0] and a[2] <= 200.0 and 0.0 <= a[1] and a[3] <= 200.0
        assert not segments_hit_box(placer.segments, a).any()
        assert not any(boxes_overlap(a, b) for b in boxes[i + 1 :])


def test_placer_refuses_text_that_cannot_fit() -> None:
    placer = Placer(_square(20.0))
    text = ["far too long for this little piece"]
    assert place_lines(placer, text, 10.0, False, (10.0, 10.0)) is None


def test_placer_avoids_a_triangle_tip() -> None:
    tri = np.array([[0.0, 0.0], [100.0, 0.0], [50.0, 300.0]])
    placer = Placer(tri)
    got = place_lines(placer, ["MARK"], 10.0, True, (50.0, 290.0))
    assert got is not None
    x0, y0, x1, y1 = got[1]
    for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        assert interior(tri, y) and any(a <= x <= b for a, b in interior(tri, y))


# The QA text checks on a hand-made page ---------------------------------------------

OUTLINE = [np.array(_square(300.0)) + 50.0]  # the piece, pt
PAGE = (400.0, 400.0)


def _text(x: float, y: float, s: str, size: float = 10.0) -> str:
    return f"BT 0 0 0 rg /F1 {size:.2f} Tf {x:.2f} {y:.2f} Td ({s}) Tj ET\n"


def _page(*ops: str) -> str:
    cut = "0 0 0 RG 1.0 w 50 50 m 350 50 l 350 350 l 50 350 l h S\n"
    return cut + "".join(ops)


def test_qa_passes_clear_labels() -> None:
    page = _page(_text(100, 300, "HEADER"), _text(100, 200, "TITLE", 20.0))
    assert _check_text("p", page, PAGE, OUTLINE) == []


def test_qa_finds_overlapping_labels() -> None:
    page = _page(_text(100, 300, "HEADER"), _text(105, 302, "NOTE"))
    found = _check_text("p", page, PAGE, OUTLINE)
    assert any("overlaps" in f.message for f in found)


def test_qa_finds_text_below_the_smallest_size() -> None:
    page = _page(_text(100, 300, "tiny", MIN_TEXT_PT - 2.0))
    found = _check_text("p", page, PAGE, OUTLINE)
    assert any("below" in f.message for f in found)


def test_qa_finds_text_across_a_line_and_off_its_piece() -> None:
    line = "0 0 1 RG 0.8 w 120 100 m 120 340 l S\n"
    page = _page(line, _text(100, 300, "ACROSS A LINE"), _text(330, 200, "OVER THE EDGE"))
    messages = [f.message for f in _check_text("p", page, PAGE, OUTLINE)]
    assert "crosses a drawn line" in messages
    assert "outside its piece's cut outline" in messages


def test_qa_accepts_text_in_the_label_band_and_footer() -> None:
    band = "%LABELS 50 0 350 45\n"
    footer = "%FOOTER\n" + _text(10, 380, "ACROSS THE ROLL")
    page = _page(band, _text(60, 20, "OVERFLOW LABEL")) + footer
    assert _check_text("p", page, PAGE, OUTLINE) == []
    # In its block a label may have the cut line run on through it (ADR-0084).
    through = _page(band, _text(60, 20, "OVERFLOW LABEL"), "0 0 0 RG 1.0 w 80 0 m 80 45 l S\n")
    assert _check_text("p", through + footer, PAGE, OUTLINE) == []
    off = _page() + "%FOOTER\n" + _text(380, 380, "RUNS OFF THE PAGE")
    assert any("off the page" in f.message for f in _check_text("p", off, PAGE, OUTLINE))


def test_text_box_spans_ascent_and_descent() -> None:
    x0, y0, x1, y1 = text_box(0.0, 0.0, "Hello", 10.0)
    assert x0 == 0.0 and x1 == pytest.approx(22.78)
    assert y0 < 0.0 < y1
    assert polygon_segments(_square(1.0)).shape == (4, 2, 2)


# A whole template page for a small piece ---------------------------------------------


def _small_page(
    tmp_path: Path, marks: list[tuple[float, float, str]]
) -> tuple[str, dict[str, Any], float]:
    """A 120 mm square piece's template page: its stream, page record and width (pt)."""
    finished = np.array(_square(0.10)) + 0.01
    sheet = Sheet(
        name="tab",
        piece="crown tab with a long name",
        kind="skin piece",
        cut_count=4,
        fabric="ripstop_nylon",
        finished=finished,
        cut=_square(0.12),
        marks=marks,
        notes=["sew the tab to the crown ring, matching the marks either side of it"],
    )
    path = tmp_path / "tab.pdf"
    tfile = TemplateFile("tab.pdf", "tab", [TemplatePage(sheet, "CROWN TAB")])
    (record,) = write_template_pdf(tfile, path, 1.524)
    (width, content), *_ = _pdf_pages(path)
    return content, dict(record), width


def test_a_small_piece_keeps_its_text_legible(tmp_path: Path) -> None:
    content, record, width = _small_page(tmp_path, [(0.06, 0.06, "1")])
    sizes = [float(s) for s in re.findall(r"/F\d ([\d.]+) Tf", content)]
    assert min(sizes) >= MIN_TEXT_PT
    # The header and the note cannot fit on a 120 mm piece: they go to its label block.
    assert "%LABELS" in content
    assert "crown tab with a long name" in content
    turned = turn_points(_square(120.0), float(record["turn_deg"]))
    outline = (turned + np.asarray(record["origin_mm"], dtype=np.float64)) * (72.0 / 25.4)
    # Only footer text is checked against the page, and the page is as wide as the record.
    assert _check_text("tab", content, (width, 1e6), [outline]) == []


def test_a_mark_off_the_piece_is_named_not_drawn(tmp_path: Path) -> None:
    content, _record, _width = _small_page(tmp_path, [(0.06, 0.06, "1"), (0.06, -2.0, "2")])
    assert "match mark 2 falls off this piece" in content


# Label blocks that may hang past the cut line (ADR-0084) -------------------------------


def test_a_block_that_fits_goes_inside() -> None:
    x, y, cost = straddle_spot(_square(300.0), 100.0, 60.0, [], np.zeros((0, 2, 2)), (150, 150))
    assert 0.0 <= x and x + 100.0 <= 300.0 and 0.0 <= y and y + 60.0 <= 300.0
    assert cost < 1.0  # no area outside (only the small distance tie-break)


def test_a_block_too_big_hangs_out_as_little_as_it_can() -> None:
    # A 150 x 50 block on a 100 mm square piece: at best a third of it hangs out.
    x, y, cost = straddle_spot(_square(100.0), 150.0, 50.0, [], np.zeros((0, 2, 2)), (50, 50))
    inside = max(0.0, min(x + 150.0, 100.0) - max(x, 0.0)) * max(
        0.0, min(y + 50.0, 100.0) - max(y, 0.0)
    )
    assert inside == pytest.approx(100.0 * 50.0, rel=0.05)
    assert cost == pytest.approx(2 * 50.0 * 50.0, rel=0.15)  # outside, and off the box


def test_a_block_never_covers_a_placed_label() -> None:
    taken = [(0.0, 0.0, 300.0, 280.0)]  # nearly the whole piece is taken
    x, y, _cost = straddle_spot(_square(300.0), 100.0, 60.0, taken, np.zeros((0, 2, 2)), (150, 150))
    assert not boxes_overlap((x, y, x + 100.0, y + 60.0), taken[0], 2.0 - 1e-6)


def test_a_block_keeps_off_feature_lines_when_it_can() -> None:
    line = np.array([[[0.0, 150.0], [300.0, 150.0]]])
    x, y, _cost = straddle_spot(_square(300.0), 100.0, 60.0, [], line, (150, 150))
    assert not segments_hit_box(line, (x, y, x + 100.0, y + 60.0)).any()


def test_the_cut_line_runs_on_over_a_label_block(tmp_path: Path) -> None:
    content, _record, _width = _small_page(tmp_path, [(0.06, 0.06, "1")])
    assert "%LABELS" in content
    backing = content.find("1.000 1.000 1.000 rg")
    assert backing >= 0  # white backing behind the block's text
    # The cut outline (1.0 pt black) is drawn again after the block's text and backing.
    cut = content.split("\n")[1]
    assert cut.startswith("0.000 0.000 0.000 RG 1.00 w")
    assert content.find(cut, backing) > backing
