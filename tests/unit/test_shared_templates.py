"""Identical special-shape skin pieces share one printed template (ADR-0066), mirrored
appendages included."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.build_pack import (
    PACK_FORMAT,
    Sheet,
    export_build_pack,
    share_templates,
    shared_sheet,
)
from envelopelab.export.qa import check_pack
from envelopelab.export.templates import shape_piece_files, template_files
from envelopelab.project import edits
from envelopelab.project.session import ProjectSession
from envelopelab.project.shapes import (
    DomeShape,
    ShapePlacement,
    default_shape,
    envelope_surface,
    shape_design,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"


def _ear_and_its_mirror() -> ProjectSession:
    """An ear that is not symmetric (leaning, uneven panels) and its mirror twin."""
    session = ProjectSession.open(FIXTURE)
    dome = default_shape("dome", session.design, "Ear")
    assert isinstance(dome, DomeShape)
    ear = dome.model_copy(
        update={
            "placement": ShapePlacement(
                gore=4, tape_position=6.8, across=0.2, lean_deg=20.0, lean_toward_deg=60.0
            ),
            "gores": 6,
            "seam_offset_deg": 15.0,
            "panel_widths": [3.0, 1.0, 2.0, 1.0, 1.0, 1.0],
        }
    )
    edits.add_shape(session, DomeShape.model_validate(ear.model_dump()))
    assert edits.set_shape_group(session, ["Ear"], "Head")
    assert edits.mirror_shape_group(session, "Head", 2.5, copy=True) == ["Ear mirror"]
    return session


@pytest.fixture(scope="module")
def pack(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, object]]:
    session = _ear_and_its_mirror()
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    out = tmp_path_factory.mktemp("pack")
    export_build_pack(session.design, placed, out, session.patterns)
    index = json.loads((out / "cad" / "index.json").read_text(encoding="utf-8"))
    return out, index


def test_a_mirrored_appendage_is_cut_from_its_twins_templates(
    pack: tuple[Path, dict[str, object]],
) -> None:
    out, index = pack
    assert index["format"] == PACK_FORMAT == "envelopelab-build-pack/7"
    sheets = index["sheets"]
    assert isinstance(sheets, list)
    skin = [s for s in sheets if s["kind"] == "skin piece"]
    ear = [s for s in skin if s["piece"].startswith("Ear-")]
    twin = [s for s in skin if s["piece"].startswith("Ear mirror-")]
    assert len(ear) == len(twin) == 7  # six gores and a tip disc each
    # Every piece of the mirror twin is cut from an ear piece's template, turned over.
    for s in twin:
        first = s["shares_template_of"]
        assert first.startswith("cad/Ear-") and s["turned_over"] is True
        assert s["template"] == next(e for e in skin if e["file"] == first)["template"]
    # Half as many skin templates as pieces at most; every one is printed from print/.
    templates = {s["template"] for s in skin}
    assert len(templates) <= len(skin) // 2
    assert all(t.startswith("print/") and (out / t).is_file() for t in templates)
    assert not any((out / "print").glob("*Ear-mirror*"))
    # The QA measures every shared piece against its template piece from the DXFs.
    assert check_pack(out) == []


def test_the_shared_page_gives_the_total_cut_and_every_piece(
    pack: tuple[Path, dict[str, object]],
) -> None:
    from envelopelab.export.qa import _pdf_pages

    out, index = pack
    entries = index["templates"]
    assert isinstance(entries, list)
    shared = [t for t in entries if t["pages"][0]["markings"] and "Ear" in t["file"]]
    assert shared
    for t in shared:
        page = t["pages"][0]
        assert any(m.startswith("Ear mirror-") for m in page["markings"])
        content = _pdf_pages(out / t["file"])[0][1]
        assert "ONE TEMPLATE FOR" in content and "TURN THE TEMPLATE OVER" in content
        assert f"cut {1 + len(page['markings'])}" in t["description"]


def test_the_build_order_names_the_shared_templates() -> None:
    from envelopelab.export.build_pack import pack_sheets

    session = _ear_and_its_mirror()
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    sheets, _pairs, _layouts = pack_sheets(session.design, placed, session.patterns)
    name = session.design.meta.name
    # The twin's pieces are cut from the ear's templates (in mirror order round the axis).
    assert set(shape_piece_files(name, sheets, "Ear mirror")) == set(
        shape_piece_files(name, sheets, "Ear")
    )
    files = template_files(name, sheets)
    skin = [f for f in files if "Ear" in f.name]
    assert len(skin) == len(shape_piece_files(name, sheets, "Ear"))


def test_the_qa_finds_a_piece_that_is_not_its_templates(
    pack: tuple[Path, dict[str, object]], tmp_path: Path
) -> None:
    import shutil

    out, _index = pack
    copy = tmp_path / "pack"
    shutil.copytree(out, copy)
    path = copy / "cad" / "index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    skin = [s for s in index["sheets"] if s["kind"] == "skin piece"]
    first = next(s for s in skin if "shares_template_of" not in s)
    other = next(
        s
        for s in skin
        if s["file"] != first["file"]
        and "shares_template_of" not in s
        and abs(s["finished_width_mm"] - first["finished_width_mm"]) > 5.0
    )
    other["shares_template_of"] = first["file"]
    other["turned_over"] = False
    path.write_text(json.dumps(index), encoding="utf-8")
    findings = [f for f in check_pack(copy) if f.check == "shared template"]
    assert any(f.file == other["file"] for f in findings)


def _piece(
    name: str,
    outline: np.ndarray,
    marks: list[tuple[float, float, str]],
    text_at: tuple[float, float] = (0.2, 0.05),
) -> Sheet:
    return Sheet(
        name=name,
        piece=name,
        kind="skin piece",
        cut_count=1,
        fabric="skin",
        finished=outline,
        cut=outline.mean(axis=0) + 1.05 * (outline - outline.mean(axis=0)),
        marks=marks,
        texts=[(*text_at, f"RIM of {name}")],
        notes=[f"{name} note"],
    )


def test_marks_and_directions_of_every_piece_are_on_the_shared_page() -> None:
    lean = np.array([[0.0, 0.0], [0.4, 0.0], [0.5, 0.6], [0.1, 0.9]])  # no symmetry
    mirror = (lean * [-1.0, 1.0])[::-1] + [3.0, 0.0]
    a = _piece("A-G1", lean, [(0.2, 0.0, "1"), (0.45, 0.3, "2")])
    b = _piece("B-G1", mirror, [(3.0 - 0.2, 0.0, "7"), (3.0 - 0.45, 0.3, "8")], (2.8, 0.05))
    c = _piece("C-G1", lean * 1.5, [])
    sheets = [a, b, c]
    share_templates(sheets)
    assert b.template == "A-G1" and b.turned_over and c.template == ""
    page = shared_sheet(a, [b])
    assert page.cut_count == 2 and page.name == "A-G1"
    assert sorted(t for _x, _y, t in page.marks) == ["1 / 7", "2 / 8"]
    for x, y, text in page.marks:
        want = {"1 / 7": (0.2, 0.0), "2 / 8": (0.45, 0.3)}[text]
        assert (x, y) == pytest.approx(want, abs=2e-3)
    assert [t for _x, _y, t in page.texts] == ["RIM of A-G1 / RIM of B-G1"]
    assert any("TURN THE TEMPLATE OVER" in n and "B-G1" in n for n in page.notes)
    assert "B-G1: B-G1 note" in page.notes


def test_pieces_of_other_colours_or_fabrics_keep_their_own_templates() -> None:
    lean = np.array([[0.0, 0.0], [0.4, 0.0], [0.5, 0.6], [0.1, 0.9]])
    a = _piece("A-G1", lean, [])
    b = _piece("B-G1", lean + 2.0, [])
    b.fabric = "other"
    c = _piece("C-G1", lean + 4.0, [])
    c.colours = [("#c00000", [1])]
    d = _piece("D-G1", lean + 6.0, [])
    share_templates([a, b, c, d])
    assert (b.template, c.template, d.template) == ("", "", "A-G1")
    assert not d.turned_over


def test_a_mirrored_tip_disc_names_each_panel_at_its_own_place() -> None:
    """The panel names round a tip disc are a few cm apart: each of the twin's lands on
    the original's mirror partner (G2 with G6), none on a neighbour's place."""
    from envelopelab.export.build_pack import pack_sheets

    session = _ear_and_its_mirror()
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    sheets, _pairs, _layouts = pack_sheets(session.design, placed, session.patterns)
    by = {s.name: s for s in sheets}
    tip, twin = by["Ear-TIP"], by["Ear mirror-TIP"]
    assert twin.template == "Ear-TIP" and twin.turned_over
    page = shared_sheet(tip, [twin])
    labels = sorted(t for _x, _y, t in page.texts if t != "TIP DISC")
    assert labels == ["G1", "G2 / G6", "G3 / G5", "G4", "G5 / G3", "G6 / G2"]
    assert len(page.ticks) == len(tip.ticks)  # the seam ticks fall on each other
