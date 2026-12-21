"""Nesting a scale model's template pieces on sheets of its paper (ADR-0085)."""

from __future__ import annotations

import json
import re
import shutil
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from envelopelab.export.build_pack import PT_PER_M, export_build_pack
from envelopelab.export.nesting import NestSettings, clearances, nest
from envelopelab.export.qa import _page_boxes, check_pack
from envelopelab.export.scale_model import PAPER_SIZES, PaperSize, ScaleModel
from envelopelab.project.gore_design import standard_gore_design
from envelopelab.solvers.membrane import FloatArray

DESIGN = standard_gore_design("small", 300.0, 9.0, 8.5, 12, 8)
LETTER = PAPER_SIZES["letter"]


def _rect(w: float, h: float) -> FloatArray:
    return np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]])


def test_margin_bottom_and_reserved_strip_stay_clear() -> None:
    margin, bottom, gap = 0.0127, 0.03, 0.005
    reserved = (margin, margin + 0.002, 0.15)
    pieces = [(f"p{k}", _rect(0.03, 0.04)) for k in range(12)]
    lay = nest(
        pieces,
        0.2159,
        NestSettings(gap, 0.2794),
        0.001,
        margin=margin,
        stock="paper",
        bottom=bottom,
        reserved=[reserved],
    )
    assert lay.margin == margin and lay.sheets
    cut = dict(pieces)
    for sheet in lay.sheets:
        outlines = [p.place(cut[p.name]) for p in sheet.placements]
        for o in outlines:
            assert o[:, 0].min() >= margin - 1e-9
            assert o[:, 0].max() <= 0.2159 - margin + 1e-9
            assert o[:, 1].min() >= bottom - 1e-9
            assert o[:, 1].max() <= 0.2794 - margin + 1e-9
            # Beside the strip within the gap, a piece starts above its top plus the gap.
            if o[:, 0].min() < reserved[1] + gap:
                assert o[:, 1].min() >= reserved[2] + gap - 1e-9
        assert all(d >= gap - 1e-9 for _i, _j, d in clearances(outlines))
    placed = sorted(p.name for s in lay.sheets for p in s.placements)
    assert placed == sorted(n for n, _c in pieces)


def test_a_piece_that_fits_only_without_the_reserved_room_is_listed() -> None:
    margin = 0.0127
    width, length = 0.2159, 0.2794
    room = width - 2 * margin
    piece = ("big", _rect(room - 0.005, 0.24))  # fits the sheet, not beside the strip kept on it
    lay = nest(
        [piece],
        width,
        NestSettings(0.005, length),
        0.001,
        margin=margin,
        stock="paper",
        reserved=[(margin, margin + 0.002, 0.15)],
    )
    assert not lay.sheets
    assert lay.not_nested == (("big", "too large for a nested sheet's free room (paper)"),)


@pytest.fixture(scope="module")
def letter_pack(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("paper")
    model = ScaleModel(20.0, LETTER, seam_allowance=0.005, tile=True)
    export_build_pack(DESIGN, [], out, scale_model=model, nest=NestSettings())
    return out


def _index(pack: Path) -> dict[str, Any]:
    index: dict[str, Any] = json.loads((pack / "cad" / "index.json").read_text(encoding="utf-8"))
    return index


def test_model_pieces_nest_on_sheets_of_the_paper(letter_pack: Path) -> None:
    assert check_pack(letter_pack) == []
    index = _index(letter_pack)
    nested = index["nested"]
    assert nested["file"] == "small-model-1-20-nested-paper.pdf"
    assert nested["paper"] == LETTER.name
    assert nested["margin_mm"] == pytest.approx(12.7)
    placed = [p["template"] for page in nested["pages"] for p in page["placements"]]
    left = [n["template"] for n in nested["not_nested"]]
    assert sorted(placed + left) == sorted(t["file"] for t in index["templates"])
    assert len(nested["pages"]) < len(placed)  # fewer sheets to print
    # Every page is a sheet of the paper, portrait or landscape.
    size = sorted((LETTER.width * PT_PER_M, (LETTER.height or 0.0) * PT_PER_M))
    for w, h, content in _page_boxes(letter_pack / nested["file"]):
        assert sorted((w, h)) == pytest.approx(size, abs=0.5)
        # One pair of calibration lines for the sheet; none on the pieces.
        body, _sep, frame = content.partition("%FOOTER")
        assert "%CAL " not in body and "%CALV " not in body
        assert frame.count("%CAL ") == 1 and frame.count("%CALV ") == 1
        assert "SCALE MODEL 1:20" in frame


def test_a_print_size_with_only_a_width_nests_on_one_long_strip(tmp_path: Path) -> None:
    strip = PaperSize.custom(0.3)
    model = ScaleModel(30.0, strip, seam_allowance=0.005)
    export_build_pack(DESIGN, [], tmp_path, scale_model=model, nest=NestSettings(max_length=1.0))
    assert check_pack(tmp_path) == []
    nested = _index(tmp_path)["nested"]
    assert nested["pages"]
    for page in nested["pages"]:
        assert page["page_width_mm"] == pytest.approx(300.0)
        assert page["page_height_mm"] <= 1000.0 + 1e-6


def _tampered(pack: Path, tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    target = tmp_path / "pack"
    shutil.copytree(pack, target)
    return target, _index(target)


def _write(pack: Path, index: dict[str, Any]) -> None:
    (pack / "cad" / "index.json").write_text(json.dumps(index), encoding="utf-8")


def test_qa_finds_a_piece_in_the_printer_margin(letter_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(letter_pack, tmp_path)
    placed = index["nested"]["pages"][0]["placements"][0]
    placed["origin_mm"][0] -= placed["origin_mm"][0] - 2.0  # its corner was at the margin
    _write(pack, index)
    assert any("into the margin" in f.message for f in check_pack(pack))


def test_qa_finds_a_nested_sheet_that_is_not_the_paper(letter_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(letter_pack, tmp_path)
    index["scale_model"]["paper_width_mm"] = 210.0
    index["scale_model"]["paper_height_mm"] = 297.0
    _write(pack, index)
    assert any(
        f.check == "page size" and "nested-paper" in f.file and "paper 210 x 297" in f.message
        for f in check_pack(pack)
    )


def test_qa_finds_a_sheet_without_its_calibration_lines(letter_pack: Path, tmp_path: Path) -> None:
    pack, index = _tampered(letter_pack, tmp_path)
    path = pack / index["nested"]["file"]
    raw = path.read_bytes()

    def drop(m: re.Match[bytes]) -> bytes:
        # Every sheet's calibration line along the page loses its comment.
        text = zlib.decompress(m.group(1)).replace(b"%CALV ", b"%XXXX ")
        return b"stream\n" + zlib.compress(text) + b"\nendstream"

    path.write_bytes(re.sub(rb"stream\n(.*?)\nendstream", drop, raw, flags=re.S))
    findings = check_pack(pack)
    assert any(f.check == "calibration" and "along" in f.message for f in findings)
