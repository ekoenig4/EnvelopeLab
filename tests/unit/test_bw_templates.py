"""One template per envelope panel row with every special shape's marks, labelled, and
template pages that read in black and white (ADR-0074)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.build_pack import export_build_pack
from envelopelab.export.qa import _page_boxes, check_pack
from envelopelab.export.templates import FEATURE_STYLES, SEW_DASH, Overlay, _clip_overlay
from envelopelab.features.primitives import Dome, EnvelopeSurface, Placement, Tube, design_primitive
from envelopelab.project.gore_design import standard_gore_design

DESIGN = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)
SURFACE = EnvelopeSurface.from_design(DESIGN)


@pytest.fixture(scope="module")
def pack(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("bw")
    shapes = [
        design_primitive(Dome("ear", Placement(3, 12.0), 1.0, 1.2, gores=6), SURFACE),
        design_primitive(Dome("ear2", Placement(9, 12.0), 1.0, 1.2, gores=6), SURFACE),
        design_primitive(Tube("horn", Placement(7, 10.0), 0.8, 0.3, 2.0), SURFACE),
    ]
    export_build_pack(DESIGN, shapes, out)
    return out


def _text(content: str) -> str:
    """Page content with PDF string escapes undone (``\\(`` reads ``(``)."""
    return content.replace("\\(", "(").replace("\\)", ")")


def _dash(pattern: tuple[float, ...]) -> str:
    return "[" + " ".join(f"{d:.2f}" for d in pattern) + "] 0 d"


def test_each_row_is_printed_once_with_every_shape_labelled(pack: Path) -> None:
    assert check_pack(pack) == []
    index = json.loads((pack / "cad" / "index.json").read_text())
    files = [t["file"] for t in index["templates"]]
    assert not any("-gore-" in f for f in files)
    rows = [f for f in files if re.search(r"-panel-[A-Z]\.pdf$", f)]
    assert len(rows) == len({f for f in rows}) == 6  # one per row
    row = next(t for t in index["templates"] if t["file"].endswith("-panel-D.pdf"))
    content = _text(_page_boxes(pack / row["file"])[0][2])
    for label in ("EAR - GORE 3", "EAR2 - GORE 9", "HORN - GORE 7"):
        assert label in content
    assert "MARKINGS (mark each on its own gore's panel only" in content
    # Each shape has its own line pattern, named in the legend.
    for pattern, _symbol in FEATURE_STYLES[:3]:
        assert _dash(pattern) in content
    assert "EAR - GORE 3 - its line and numbered marks" in content


def test_no_page_names_a_line_by_its_colour(pack: Path) -> None:
    index = json.loads((pack / "cad" / "index.json").read_text())
    for t in index["templates"]:
        for _w, _h, raw in _page_boxes(pack / t["file"]):
            content = _text(raw)
            assert "RED -" not in content and "BLUE -" not in content
            assert "solid red" not in content and "dashed red" not in content
            assert "SEW LINE (dotted)" in content and _dash(SEW_DASH) in content
            assert "DIMENSION (end ticks)" in content


def test_a_half_gore_carries_the_marks_on_its_own_side() -> None:
    line = np.array([[-0.4, 1.0], [0.0, 1.2], [0.4, 1.0]])
    ov = Overlay(
        "ear - GORE 3",
        [line],
        holes=[(-0.1, 1.1, 0.05)],
        marks=[(-0.3, 1.05, "1"), (0.3, 1.05, "2")],
    )
    left = _clip_overlay(ov, "left")
    right = _clip_overlay(ov, "right")
    assert left is not None and right is not None
    assert left.lines[0][:, 0].max() == pytest.approx(0.0) and len(left.lines) == 1
    assert right.lines[0][:, 0].min() == pytest.approx(0.0)
    assert [m[2] for m in left.marks] == ["1"] and [m[2] for m in right.marks] == ["2"]
    assert left.holes and not right.holes
    assert _clip_overlay(Overlay("x", marks=[(0.3, 1.0, "1")]), "left") is None


def test_a_label_goes_on_the_part_of_its_line_on_the_piece() -> None:
    from envelopelab.export.templates import _label_point

    panel = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    # A footprint line mostly off this panel: its mean is off it, the label is not.
    line = np.column_stack([np.linspace(-3.0, 0.8, 40), np.full(40, 0.5)])
    x, y = _label_point(line, panel)
    assert 0.0 < x < 1.0 and y == pytest.approx(0.5)
    off = np.array([[2.0, 2.0], [3.0, 2.0]])
    assert _label_point(off, panel) == pytest.approx([2.5, 2.0])
