"""Scale-model pieces larger than the paper split across overlapping sheets (ADR-0073)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.build_pack import export_build_pack, pack_sheets
from envelopelab.export.qa import _page_boxes, check_pack
from envelopelab.export.scale_model import (
    PAPER_SIZES,
    TILE_OVERLAP,
    ScaleModel,
    fit_scale,
    tile_counts,
    tiling,
)
from envelopelab.export.templates import PT_PER_M
from envelopelab.project.gore_design import standard_gore_design

DESIGN = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)
LETTER = PAPER_SIZES["letter"]


def _rect(w: float, h: float) -> np.ndarray:
    return np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]])


def test_a_long_strip_takes_the_fewest_overlapping_sheets() -> None:
    model = ScaleModel(1.0, LETTER, tile=True)  # printable 190.5 x 254 mm
    one = tiling(_rect(0.1, 0.2), model)
    assert one.count == 1
    long = tiling(_rect(0.05, 0.60), model)
    # Laid along the 254 mm: 3 sheets of 254 mm overlapping 10 mm cover 742 mm.
    assert (long.columns * long.rows) == 3 and long.height + long.width == pytest.approx(0.65)
    span = max(long.width, long.height)
    room = max(long.window)
    count = max(long.columns, long.rows)
    assert (count - 1) * (room - TILE_OVERLAP) + room >= span
    assert (count - 2) * (room - TILE_OVERLAP) + room < span
    wins = long.windows()
    assert len(wins) == 3 and wins[0][:2] == (0, 0)
    big = tiling(_rect(0.45, 0.45), model)
    assert big.count == 6  # 3 x 2 sheets


def test_a_tiled_model_pack_prints_every_piece_on_paper_sized_sheets(tmp_path: Path) -> None:
    sheets = pack_sheets(DESIGN)[0]
    n = fit_scale(sheets, ScaleModel(1.0, LETTER))
    model = ScaleModel(math.ceil(n / 2.5), LETTER, tile=True)
    counts = tile_counts(sheets, model)
    assert counts and max(counts.values()) > 1
    out = tmp_path / "model"
    export_build_pack(DESIGN, [], out, scale_model=model)
    assert check_pack(out) == []
    index = json.loads((out / "cad" / "index.json").read_text())
    assert index["format"] == "envelopelab-build-pack/8"
    assert index["scale_model"]["tile"] is True
    assert index["scale_model"]["tile_overlap_mm"] == pytest.approx(10.0)
    paper = {(round(LETTER.width * PT_PER_M), round(11.0 * 0.0254 * PT_PER_M))}
    paper |= {(h, w) for w, h in paper}
    tiled: dict[str, list[int]] = {}
    for t in index["templates"]:
        for (w, h, content), page in zip(_page_boxes(out / t["file"]), t["pages"], strict=True):
            assert (round(w), round(h)) in paper  # never an enlarged page
            assert "LARGER THAN" not in content
            assert re.search(r"%CAL \d+ \d+", content)  # a calibration line on every sheet
            if "tile" in page:
                tiled.setdefault(page["sheet"], []).append(page["tile"])
                assert f"SHEET {page['tile']} OF {page['tiles']}" in content
                assert " re W n " in content  # the piece is clipped to the sheet
    assert tiled
    for got in tiled.values():
        assert got == list(range(1, len(got) + 1))
    # QA catches a missing sheet.
    path = out / "cad" / "index.json"
    for t in index["templates"]:
        for page in t["pages"]:
            if page.get("tile") == 2:
                page["tile"] = 3
                break
        else:
            continue
        break
    path.write_text(json.dumps(index))
    assert any(f.check == "template" for f in check_pack(out))


def test_without_tiling_large_pieces_stay_whole_and_flagged(tmp_path: Path) -> None:
    out = tmp_path / "big"
    export_build_pack(DESIGN, [], out, scale_model=ScaleModel(5.0))
    index = json.loads((out / "cad" / "index.json").read_text())
    assert index["scale_model"]["tile"] is False
    assert not any("tile" in p for t in index["templates"] for p in t["pages"])
