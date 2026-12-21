"""Nesting template pieces on shared roll-wide sheets (ADR-0082)."""

from __future__ import annotations

import json
import re
import shutil
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from envelopelab.export.build_pack import PT_PER_M, export_build_pack
from envelopelab.export.nesting import (
    NestLayout,
    NestSettings,
    clearances,
    column_profile,
    nest,
    piece_turns,
)
from envelopelab.export.qa import check_pack
from envelopelab.export.templates import MARGIN, roll_fit, turn_points
from envelopelab.project.gore_design import standard_gore_design
from envelopelab.solvers.membrane import FloatArray

ROLL = 60 * 0.0254  # m


def _rect(w: float, h: float) -> FloatArray:
    return np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]])


def _trapezoid(bottom: float, top: float, h: float) -> FloatArray:
    d = (bottom - top) / 2
    return np.array([[0.0, 0.0], [bottom, 0.0], [bottom - d, h], [d, h]])


def _outlines(layout: NestLayout, pieces: list[tuple[str, FloatArray]]) -> list[list[FloatArray]]:
    cut = dict(pieces)
    return [[p.place(cut[p.name]) for p in s.placements] for s in layout.sheets]


def _check_layout(layout: NestLayout, pieces: list[tuple[str, FloatArray]], gap: float) -> None:
    placed = [p.name for s in layout.sheets for p in s.placements]
    left = [n for n, _why in layout.not_nested]
    assert sorted(placed + left) == sorted(n for n, _c in pieces)
    for sheet, outlines in zip(layout.sheets, _outlines(layout, pieces), strict=True):
        assert sheet.width == pytest.approx(layout.roll_width)
        assert sheet.length <= layout.settings.max_length + 1e-9
        for o in outlines:
            assert o[:, 0].min() >= MARGIN - 1e-9 and o[:, 1].min() >= MARGIN - 1e-9
            assert o[:, 0].max() <= sheet.width - MARGIN + 1e-9
            assert o[:, 1].max() <= sheet.length - MARGIN + 1e-9
        for _i, _j, d in clearances(outlines):
            assert d >= gap - 1e-9


def test_column_profile_is_exact_for_a_slanted_edge() -> None:
    # A right triangle: the hypotenuse y = x crosses each column of 0.1 m.
    lo, hi = column_profile(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]), 0.1)
    assert len(lo) == 10
    np.testing.assert_allclose(lo, 0.0, atol=1e-12)
    np.testing.assert_allclose(hi, 0.1 * np.arange(1, 11), atol=1e-12)


def test_rectangles_fill_the_roll_across() -> None:
    pieces = [(f"r{k}", _rect(0.30, 1.6)) for k in range(4)]
    layout = nest(pieces, ROLL, NestSettings(gap=0.01))
    # Four 300 mm pieces upright (1.6 m does not fit across the roll) side by side.
    assert len(layout.sheets) == 1
    assert layout.sheets[0].length == pytest.approx(1.6 + 2 * MARGIN, abs=1e-9)
    _check_layout(layout, pieces, 0.01)


def test_tapered_pieces_interlock_head_to_tail() -> None:
    # Gore-like trapezoids: nested pieces take less roll than their boxes stacked.
    pieces = [(f"g{k}", _trapezoid(0.6, 0.1, 1.8)) for k in range(6)]
    layout = nest(pieces, ROLL)
    _check_layout(layout, pieces, layout.settings.gap)
    turns = {p.angle for s in layout.sheets for p in s.placements}
    assert len(turns) >= 2  # some turned a half turn against their neighbours
    one_page_each = sum(roll_fit(c, ROLL).along for _n, c in pieces)
    assert layout.length < 0.5 * one_page_each


def test_oversize_and_overlong_pieces_are_reported_not_dropped() -> None:
    pieces = [
        ("big", _rect(2.0, 2.0)),
        ("long", _rect(0.3, 6.0)),
        ("ok", _rect(0.3, 0.3)),
    ]
    layout = nest(pieces, ROLL, NestSettings(max_length=3.0))
    reasons = dict(layout.not_nested)
    assert "wider than the 1524 mm roll" in reasons["big"]
    assert "longer than a nested sheet" in reasons["long"]
    assert [p.name for s in layout.sheets for p in s.placements] == ["ok"]


def test_sheets_never_exceed_their_length() -> None:
    pieces = [(f"r{k}", _rect(1.2, 1.0)) for k in range(5)]
    layout = nest(pieces, ROLL, NestSettings(max_length=2.5))
    assert len(layout.sheets) == 3  # two 1 m pieces (+ gap, margins) fit in 2.5 m
    _check_layout(layout, pieces, layout.settings.gap)


def test_turns_keep_the_grain_square_to_the_page() -> None:
    assert piece_turns(_rect(0.3, 1.0), ROLL) == (90.0, 270.0, 0.0, 180.0)
    assert piece_turns(_rect(0.3, 1.6), ROLL) == (0.0, 180.0)
    assert piece_turns(_rect(2.0, 2.0), ROLL) == ()


def test_settings_and_names_are_checked() -> None:
    with pytest.raises(ValueError, match="gap"):
        NestSettings(gap=0.0)
    with pytest.raises(ValueError, match="length"):
        NestSettings(max_length=0.01)
    with pytest.raises(ValueError, match="unique"):
        nest([("a", _rect(0.1, 0.1)), ("a", _rect(0.1, 0.1))], ROLL)


def test_extra_lines_stay_clear_of_other_pieces() -> None:
    # Lines drawn with a piece (a band of labels beside it) are kept clear like it.
    tri = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    pieces = [("tri", tri), ("small", _rect(0.2, 0.2))]

    def band(name: str, angle: float) -> list[FloatArray]:
        if name != "tri":
            return []
        turned = turn_points(tri, angle)
        lo, hi = turned.min(axis=0), turned.max(axis=0)
        x0, x1, y = lo[0], hi[0], lo[1]
        return [
            np.array([[x0, y - 0.3], [x1, y - 0.3], [x1, y - 0.05], [x0, y - 0.05], [x0, y - 0.3]])
        ]

    kept = nest(pieces, ROLL, extra=band)
    _check_layout(kept, pieces, kept.settings.gap)
    at = {p.name: p for p in kept.sheets[0].placements}
    (line,) = band("tri", at["tri"].angle)
    seg = line + np.asarray(at["tri"].origin)
    box = at["small"].place(_rect(0.2, 0.2))
    lo, hi = box.min(axis=0), box.max(axis=0)
    slo, shi = seg.min(axis=0), seg.max(axis=0)
    apart = max(slo[0] - hi[0], lo[0] - shi[0], slo[1] - hi[1], lo[1] - shi[1])
    assert apart >= kept.settings.gap - 1e-9
    assert seg[:, 1].min() >= MARGIN - 1e-9  # the band is on the sheet too


def test_a_block_left_of_the_outline_keeps_the_outline_in_place() -> None:
    # A label block hanging off a piece's left side (ADR-0084): the outline's own profile
    # must stay where the outline is, not slide to the block's left edge.
    tall = _rect(0.3, 0.8)
    pieces = [("tall", tall), *[(f"r{k}", _rect(0.25, 0.25)) for k in range(12)]]

    def block(name: str, angle: float) -> list[FloatArray]:
        if name != "tall":
            return []
        turned = turn_points(tall, angle)
        lo, hi = turned.min(axis=0), turned.max(axis=0)
        x0, x1 = lo[0] - 0.17, lo[0] + 0.03  # straddles the left edge
        y0, y1 = hi[1] - 0.15, hi[1] - 0.05
        return [np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])]

    kept = nest(pieces, ROLL, extra=block)
    _check_layout(kept, pieces, kept.settings.gap)


@settings(max_examples=25, deadline=None)
@given(
    st.lists(
        st.tuples(st.floats(0.05, 1.4), st.floats(0.0, 0.9), st.floats(0.05, 2.0), st.booleans()),
        min_size=1,
        max_size=12,
    )
)
def test_nested_pieces_never_overlap_and_stay_on_the_sheet(
    shapes: list[tuple[float, float, float, bool]],
) -> None:
    pieces = []
    for k, (w, taper, h, tri) in enumerate(shapes):
        poly = _trapezoid(w, w * taper, h) if not tri else np.array([[0, 0], [w, 0], [0, h]])
        pieces.append((f"p{k}", np.asarray(poly, dtype=float)))
    layout = nest(pieces, ROLL, NestSettings(max_length=3.0))
    _check_layout(layout, pieces, layout.settings.gap)


# A pack with nesting on --------------------------------------------------------------

DESIGN = standard_gore_design("small", 300.0, 9.0, 8.5, 12, 8)


@pytest.fixture(scope="module")
def nested_pack(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("nested")
    export_build_pack(DESIGN, [], out, nest=NestSettings())
    return out


def _index(pack: Path) -> dict[str, Any]:
    index: dict[str, Any] = json.loads((pack / "cad" / "index.json").read_text(encoding="utf-8"))
    return index


def test_nested_pack_passes_the_output_qa(nested_pack: Path) -> None:
    assert check_pack(nested_pack) == []
    index = _index(nested_pack)
    nested = index["nested"]
    assert nested["file"] == "small-nested-roll.pdf"
    assert (nested_pack / nested["file"]).is_file()
    placed = [p["template"] for page in nested["pages"] for p in page["placements"]]
    assert sorted(placed) == sorted(t["file"] for t in index["templates"])
    assert len(nested["pages"]) < len(index["templates"])
    assert nested["nested_along_mm"] < nested["templates_along_mm"]
    # The one-page-per-piece templates are still written.
    assert all((nested_pack / t["file"]).is_file() for t in index["templates"])


def test_each_nested_page_has_one_pair_of_calibration_lines(nested_pack: Path) -> None:
    """One calibration pair per printed page, not per piece (ADR-0086): the pieces on a
    nested roll sheet draw none, the sheet draws one each way after its footer, and every
    template page keeps its own."""
    from envelopelab.export.qa import _page_boxes

    nested = _index(nested_pack)["nested"]
    pages = _page_boxes(nested_pack / nested["file"])
    assert len(pages) == len(nested["pages"])
    for _w, h, content in pages:
        pieces, _f, sheet = content.partition("%FOOTER")
        assert "%CAL" not in pieces
        assert sheet.count("%CAL ") == 1 and sheet.count("%CALV ") == 1
        along_mm = float(sheet.split("%CALV ")[1].split()[0])
        assert h / PT_PER_M * 1000.0 > along_mm  # the line along is on the page
    for t in _index(nested_pack)["templates"]:
        for _w, _h, content in _page_boxes(nested_pack / t["file"]):
            assert content.count("%CAL ") == 1 and content.count("%CALV ") == 1


def test_qa_finds_a_piece_with_its_own_calibration_line(nested_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(nested_pack, tmp_path)
    pdf = pack / index["nested"]["file"]
    data = pdf.read_bytes()
    # A piece drawing its own line, before the footer (the QA reads streams by pattern).
    m = next(
        m
        for m in re.finditer(rb"stream\n(.*?)\nendstream", data, re.S)
        if b"%PLACE " in zlib.decompress(m.group(1))
    )
    text = zlib.decompress(m.group(1)).replace(b"%PLACE ", b"%CAL 100 10\n%PLACE ", 1)
    pdf.write_bytes(data[: m.start(1)] + zlib.compress(text) + data[m.end(1) :])
    assert any("its own calibration" in f.message for f in check_pack(pack))


def test_the_print_summary_counts_the_pages_written(nested_pack: Path) -> None:
    from envelopelab.export.print_summary import print_summary
    from envelopelab.export.qa import _page_boxes

    index = _index(nested_pack)
    summary = print_summary(index)
    written = sum(len(_page_boxes(nested_pack / t["file"])) for t in index["templates"])
    assert summary.pages == written
    nested = summary.nested
    assert nested is not None
    assert nested.sheets == len(_page_boxes(nested_pack / index["nested"]["file"]))
    assert nested.pieces + nested.left_out == summary.pieces
    assert summary.saved == summary.pages - nested.pages > 0


def test_an_export_reports_its_progress_and_can_be_cancelled(tmp_path: Path) -> None:
    from envelopelab.export.build_pack import ExportCancelledError, PackExtras

    calls: list[tuple[str, float]] = []
    extras = PackExtras(include=frozenset({"spec", "index"}))
    export_build_pack(
        DESIGN,
        [],
        tmp_path / "pack",
        extras=extras,
        nest=NestSettings(),
        progress=lambda text, done: calls.append((text, done)),
    )
    done = [d for _t, d in calls]
    assert done == sorted(done) and 0.0 <= done[0] and done[-1] >= 0.99
    texts = " | ".join(t for t, _d in calls)
    for step in ("Making the pieces", "Writing Spec summary", "Nesting:", "Writing template"):
        assert step in texts

    def cancel(text: str, _done: float) -> None:
        if text.startswith("Writing template"):
            raise ExportCancelledError(text)

    with pytest.raises(ExportCancelledError):
        export_build_pack(DESIGN, [], tmp_path / "stopped", progress=cancel)
    assert not (tmp_path / "stopped" / "cad" / "index.json").exists()


def test_pack_without_nesting_has_no_nested_sheets(tmp_path: Path) -> None:
    export_build_pack(DESIGN, [], tmp_path)
    assert "nested" not in _index(tmp_path)
    assert not list(tmp_path.glob("*nested*"))


def _tampered(pack: Path, tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    target = tmp_path / "pack"
    shutil.copytree(pack, target)
    return target, _index(target)


def _write(pack: Path, index: dict[str, Any]) -> None:
    (pack / "cad" / "index.json").write_text(json.dumps(index), encoding="utf-8")


def test_qa_finds_overlapping_nested_pieces(nested_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(nested_pack, tmp_path)
    page = next(p for p in index["nested"]["pages"] if len(p["placements"]) > 1)
    page["placements"][1]["origin_mm"] = page["placements"][0]["origin_mm"]
    page["placements"][1]["turn_deg"] = page["placements"][0]["turn_deg"]
    _write(pack, index)
    assert any(f.check == "nesting" and "apart" in f.message for f in check_pack(pack))


def test_qa_finds_a_template_missing_from_the_nested_sheets(
    nested_pack: Path, tmp_path: Path
) -> None:
    pack, index = _tampered(nested_pack, tmp_path)
    page = next(p for p in index["nested"]["pages"] if len(p["placements"]) > 1)
    gone = page["placements"].pop()
    _write(pack, index)
    findings = check_pack(pack)
    assert any(f.file == gone["template"] and f.check == "nesting" for f in findings)


def test_qa_finds_a_piece_off_the_sheet(nested_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(nested_pack, tmp_path)
    index["nested"]["pages"][0]["placements"][0]["origin_mm"][0] += 500.0
    _write(pack, index)
    assert any("off the sheet" in f.message for f in check_pack(pack))
