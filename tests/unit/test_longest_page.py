"""The longest page on stock of any length (ADR-0087): a piece longer than it is printed
on consecutive overlapping pages, full size on the roll and on a model's paper with only
a width."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.build_pack import BuildPackError, export_build_pack
from envelopelab.export.nesting import NestSettings
from envelopelab.export.qa import _page_boxes, _stroke_segments, check_pack
from envelopelab.export.scale_model import TILE_OVERLAP, PaperSize, ScaleModel, tiling
from envelopelab.export.templates import PT_PER_M, _split_cuts
from envelopelab.project.gore_design import standard_gore_design

DESIGN = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)


def _index(out: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads((out / "cad" / "index.json").read_text())
    return data


def test_a_long_full_size_piece_is_split_into_pages_no_longer_than_the_limit(
    tmp_path: Path,
) -> None:
    out = tmp_path / "pack"
    export_build_pack(DESIGN, [], out, roll_length=1.5)
    assert check_pack(out) == []
    index = _index(out)
    assert index["format"] == "envelopelab-build-pack/9"
    assert index["max_page_length_mm"] == pytest.approx(1500.0)
    split = 0
    for t in index["templates"]:  # type: ignore[attr-defined]
        boxes = _page_boxes(out / t["file"])
        for (_w, h, content), page in zip(boxes, t["pages"], strict=True):
            assert h <= 1.5 * PT_PER_M + 1.0
            assert page["along_roll_mm"] <= 1500.0 + 0.1
            # Every page has its own pair of calibration lines.
            assert len(re.findall(r"%CAL \d+ \d+", content)) == 1
            assert len(re.findall(r"%CALV \d+ \d+", content)) == 1
            if "tile" in page:
                split += 1
                assert f"PAGE {page['tile']} OF {page['tiles']} ALONG THE PIECE" in content
                assert " re W n " in content  # the drawing is clipped to the page's part
                if page["tile"] < page["tiles"]:
                    assert page["along_roll_mm"] == pytest.approx(1500.0, abs=0.1)
    assert split > 0
    # Without a limit every piece stays on one page.
    whole = tmp_path / "whole"
    export_build_pack(DESIGN, [], whole)
    plain = _index(whole)
    assert plain["max_page_length_mm"] is None
    assert not any("tile" in p for t in plain["templates"] for p in t["pages"])  # type: ignore[attr-defined]


def test_the_qa_catches_a_page_longer_than_the_limit(tmp_path: Path) -> None:
    out = tmp_path / "pack"
    export_build_pack(DESIGN, [], out)
    index = _index(out)
    index["max_page_length_mm"] = 1500.0
    (out / "cad" / "index.json").write_text(json.dumps(index))
    assert any(f.check == "page size" and "longest" in f.message for f in check_pack(out))


def test_cuts_fall_where_no_label_is_split() -> None:
    # A drawing 1000 pt tall, 400 pt a page, overlapping 10 pt; a label across 395 pt.
    boxes = np.array([[0.0, 385.0, 50.0, 398.0]])
    cuts = _split_cuts(boxes, 1000.0, 400.0, 10.0)
    assert cuts[0][0] == 0.0 and cuts[-1][1] == 1000.0
    for (_lo, hi), (lo2, _hi2) in zip(cuts[:-1], cuts[1:], strict=True):
        assert hi - lo2 == pytest.approx(10.0)
    top = cuts[0][1]
    assert top <= 385.0 and top - 10.0 >= 0.0  # the label goes whole to the next page
    assert all(hi - lo <= 400.0 + 1e-9 for lo, hi in cuts)


def test_a_split_page_counts_only_the_lines_it_prints() -> None:
    content = (
        "0 0 m 100 0 l S\n"
        "q 0.00 50.00 100.00 50.00 re W n 1 0 0 1 0.00 0.00 cm\n"
        "0 10 m 100 10 l S\nQ\n"
    )
    segs, clips = _stroke_segments(content)
    assert segs.shape == (2, 2, 2)
    assert np.isinf(clips[0]).all()
    assert clips[1].tolist() == [0.0, 50.0, 100.0, 100.0]


def test_a_long_model_piece_on_width_only_paper_is_split_along_its_length(
    tmp_path: Path,
) -> None:
    paper = PaperSize.custom(1.0668, None, 0.6)
    assert paper.name == "max width 1067 mm, pages up to 600 mm"
    model = ScaleModel(3.0, paper, margin=0.0127, seam_allowance=0.0254)
    out = tmp_path / "model"
    # The paper's own longest page counts, not the roll's.
    export_build_pack(DESIGN, [], out, scale_model=model, roll_length=5.0, nest=NestSettings())
    assert check_pack(out) == []
    index = _index(out)
    assert index["max_page_length_mm"] == pytest.approx(600.0)
    assert index["scale_model"]["paper_max_length_mm"] == pytest.approx(600.0)  # type: ignore[index]
    assert index["nested"]["max_length_mm"] == pytest.approx(600.0)  # type: ignore[index]
    split = 0
    for t in index["templates"]:  # type: ignore[attr-defined]
        for (_w, h, content), page in zip(_page_boxes(out / t["file"]), t["pages"], strict=True):
            if "LARGER THAN THE" in content:
                continue  # wider than the paper, tiling off: whole, in red
            assert page["page_height_mm"] <= 600.0 + 0.1
            assert h <= 0.6 * PT_PER_M + 1.0
            if page.get("tiles", 1) > 1:
                split += 1
                assert page["tile_column"] == 1  # tiling off: split along only
    assert split > 0


def test_a_long_page_limit_never_turns_width_only_paper() -> None:
    model = ScaleModel(1.0, PaperSize.custom(0.3, None, 0.4), margin=0.01)
    cut = np.array([[0.0, 0.0], [0.2, 0.0], [0.2, 1.0], [0.0, 1.0]])
    tl = tiling(cut, model)
    assert not tl.landscape and tl.columns == 1
    assert tl.window[1] == pytest.approx(0.38)
    assert (tl.rows - 1) * (tl.window[1] - TILE_OVERLAP) + tl.window[1] >= tl.height


def test_a_longest_page_must_be_a_length(tmp_path: Path) -> None:
    with pytest.raises(BuildPackError):
        export_build_pack(DESIGN, [], tmp_path / "x", roll_length=-1.0)
    with pytest.raises(BuildPackError):
        PaperSize.custom(0.3, None, 0.0)
    with pytest.raises(BuildPackError):
        PaperSize("A4 with a length", 0.21, 0.297, 1.0)


def test_nested_roll_sheets_are_no_longer_than_the_roll(tmp_path: Path) -> None:
    out = tmp_path / "nest"
    export_build_pack(DESIGN, [], out, roll_length=1.2, nest=NestSettings())
    assert check_pack(out) == []
    nested = _index(out)["nested"]
    assert nested["max_length_mm"] == pytest.approx(1200.0)  # type: ignore[index]
    assert all(p["along_roll_mm"] <= 1200.1 for p in nested["pages"])  # type: ignore[index]


def test_a_50_m_roll_nests_past_the_pdf_page_limit(tmp_path: Path) -> None:
    # ADR-0088: the roll's longest page may pass 200 in; such a page is written with a
    # larger user unit and still measures true.
    out = tmp_path / "long"
    export_build_pack(DESIGN, [], out, roll_width=4.0, roll_length=50.0, nest=NestSettings())
    assert check_pack(out) == []
    index = _index(out)
    nested = index["nested"]
    assert nested["max_length_mm"] == pytest.approx(50000.0)  # type: ignore[index]
    longest = max(p["along_roll_mm"] for p in nested["pages"])  # type: ignore[index]
    assert 5080.0 < longest <= 50000.0
    data = (out / nested["file"]).read_bytes()  # type: ignore[index]
    assert data.startswith(b"%PDF-1.6") and b"/UserUnit" in data
    pages = _page_boxes(out / nested["file"])  # type: ignore[index]
    assert max(h for _w, h, _c in pages) / PT_PER_M * 1000.0 == pytest.approx(longest, abs=1.0)
