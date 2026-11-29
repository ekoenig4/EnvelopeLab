"""Standardized panels (ADR-0067): a shape's rim gores that differ only where the rim
meets the envelope are cut from one template and marked from small rim pages."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.build_pack import (
    Sheet,
    clip_below,
    export_build_pack,
    pack_sheets,
    wrap_list,
)
from envelopelab.export.qa import check_pack
from envelopelab.geometry.congruence import fit_edges, polygon_union
from envelopelab.project import edits
from envelopelab.project.model import dump_project, load_project_text
from envelopelab.project.session import ProjectSession
from envelopelab.project.shapes import (
    DomeShape,
    ShapePlacement,
    default_shape,
    envelope_surface,
    shape_design,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"


def _antenna(standardize: bool = True, mirror: bool = False) -> ProjectSession:
    """A tall dome split across, centred in its gore with no lean: the rim gores differ
    only where the curved envelope meets the rim (as an antenna does)."""
    session = ProjectSession.open(FIXTURE)
    dome = default_shape("dome", session.design, "Ant")
    spec = dome.model_copy(
        update={
            "placement": ShapePlacement(gore=4, tape_position=6.8),
            "gores": 8,
            "splits": [0.5],
            "base_radius": 0.5,
            "height": 1.5,
            "standardize": standardize,
        }
    )
    edits.add_shape(session, DomeShape.model_validate(spec.model_dump()))
    if mirror:
        assert edits.add_symmetry_axis(session, "Axis", 2.0)
        assert edits.mirror_shape(session, "Ant", "Axis")
    return session


def _sheets(session: ProjectSession, standardize: tuple[str, ...]) -> list[Sheet]:
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    sheets, _pairs, _layouts = pack_sheets(
        session.design, placed, session.patterns, standardize=standardize
    )
    return [s for s in sheets if s.kind == "skin piece"]


def test_rim_gores_differing_only_at_the_rim_are_cut_from_one_template() -> None:
    session = _antenna()
    plain = _sheets(session, ())
    rim = [s for s in plain if "rim" in s.edges]
    # Identical within 1 mm only in mirror pairs: the rim crosses each gore elsewhere.
    assert len({s.template or s.name for s in rim}) > 3
    standard = _sheets(session, ("Ant",))
    rim = [s for s in standard if "rim" in s.edges]
    deep = {s.template or s.name for s in rim}
    assert len(deep) == 1  # every rim gore on the deepest one's template
    (first,) = (s for s in rim if s.name in deep)
    assert first.finished_size[1] == pytest.approx(max(s.finished_size[1] for s in rim), abs=1e-6)
    assert all(s.trimmed for s in rim if s is not first)
    # The template's cut line holds every piece's cut outline: adding one adds nothing.
    template = first.template_cut
    assert template is not None

    def area(c: np.ndarray) -> float:
        return 0.5 * abs(
            float(np.dot(c[:, 0], np.roll(c[:, 1], -1)) - np.dot(c[:, 1], np.roll(c[:, 0], -1)))
        )

    for s in rim:
        if s is first:
            continue
        union = polygon_union(template, s.motion.apply(s.cut))
        assert union is not None and area(union) == pytest.approx(area(template), abs=1e-6)
        assert s.motion.deviation <= 1e-3
    # The upper tier and the tip are identical anyway (shared, not trimmed).
    assert not any(s.trimmed for s in standard if "rim" not in s.edges)


def test_a_standardized_pack_has_rim_pages_and_passes_the_qa(tmp_path: Path) -> None:
    session = _antenna()
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    export_build_pack(session.design, placed, tmp_path, session.patterns, standardize=["Ant"])
    assert check_pack(tmp_path) == []
    index = json.loads((tmp_path / "cad" / "index.json").read_text(encoding="utf-8"))
    rim = [e for e in index["sheets"] if e["kind"] == "skin piece" and "G" in e["piece"]]
    rim = [e for e in rim if e["piece"].endswith("A")]
    assert {e["template"] for e in rim} == {rim[0]["template"]} or len(
        {e["template"] for e in rim}
    ) == 1
    trimmed = [e for e in rim if e.get("trim_to_own_rim")]
    assert len(trimmed) == len(rim) - 1
    # Every rim gore has its rim page (mark only), in print/, listing it.
    pages = {t["file"]: t for t in index["templates"]}
    for e in rim:
        page = pages[e["rim_page"]]
        assert "-rim-" in e["rim_page"] and "mark only" in page["description"]
        assert Path(e["file"]).stem in page["pages"][0]["markings"]
    rim_pages = [f for f in pages if "-rim-" in f]
    # One per rim, unless the rim line and the numbered marks are the same (a twin's).
    assert len(rim_pages) == len(rim)
    # A rim page is small: the bottom of the template only.
    main = pages[rim[0]["template"]]["pages"][0]
    for f in rim_pages:
        page = pages[f]["pages"][0]
        assert page["along_roll_mm"] * page["across_roll_mm"] < 0.3 * (
            main["along_roll_mm"] * main["across_roll_mm"]
        )


def test_the_qa_finds_a_trimmed_piece_that_does_not_fit_its_template(tmp_path: Path) -> None:
    session = _antenna()
    surface = envelope_surface(session.design, session.patterns)
    placed = [shape_design(s, surface) for s in session.state.shapes]
    export_build_pack(session.design, placed, tmp_path, session.patterns, standardize=["Ant"])
    path = tmp_path / "cad" / "index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    tip = next(e for e in index["sheets"] if e["piece"] == "Ant-TIP")
    upper = next(e for e in index["sheets"] if e["piece"] == "Ant-G1B")
    tip.update(
        shares_template_of=upper["file"],
        template=upper["template"],
        trim_to_own_rim=True,
        turned_over=False,
    )
    path.write_text(json.dumps(index), encoding="utf-8")
    assert any(f.file == tip["file"] and f.check == "shared template" for f in check_pack(tmp_path))


def test_a_mirror_twin_follows_its_shape_and_shares_the_template() -> None:
    session = _antenna(mirror=True)
    twin = next(s for s in session.state.shapes if s.mirror is not None)
    assert twin.standardize  # copied with the mirror image
    edits.update_shape(session, "Ant", {"standardize": False})
    twin = next(s for s in session.state.shapes if s.mirror is not None)
    assert not twin.standardize
    edits.update_shape(session, "Ant", {"standardize": True})
    names = tuple(s.name for s in session.state.shapes)
    sheets = _sheets(session, names)
    rim = [s for s in sheets if "rim" in s.edges]
    assert len({s.template or s.name for s in rim}) == 1
    assert any(s.turned_over for s in rim if s.name.startswith(twin.name))
    # Each rim page marks a gore and its twin's (the same rim and numbered marks), so
    # the twin adds no rim pages.
    from envelopelab.export.templates import template_files

    files = template_files(session.design.meta.name, sheets)
    rim_files = [f for f in files if f.kind == "rim"]
    assert len(rim_files) <= len(rim)
    assert sum(len(f.pages[0].overlays) for f in rim_files) == len(rim)


def test_the_setting_is_saved_only_when_on_and_old_files_read_without_it() -> None:
    session = _antenna(standardize=False)
    data = json.loads(dump_project(session.project))
    assert data["format_version"] == 13
    assert "standardize" not in data["state"]["shapes"][0]
    edits.update_shape(session, "Ant", {"standardize": True})
    data = json.loads(dump_project(session.project))
    assert data["state"]["shapes"][0]["standardize"] is True
    assert load_project_text(json.dumps(data)).state.shapes[0].standardize
    data["format_version"] = 11
    del data["state"]["shapes"][0]["standardize"]
    old = load_project_text(json.dumps(data))
    assert old.format_version == 13 and not old.state.shapes[0].standardize


def test_edges_fit_along_a_longer_piece_and_turned_over() -> None:
    """A piece whose rim is higher up lies along part of a deeper piece's sides."""
    t = np.linspace(0.0, 1.0, 40)
    right = np.column_stack([0.3 + 0.05 * np.sin(3 * t), 2.0 * t])
    left = np.column_stack([-0.3 - 0.08 * np.sin(2 * t), 2.0 * t])[::-1]
    top = np.array([[right[-1, 0], 2.0], [left[0, 0], 2.0]])
    short = slice(5, None)  # the shorter piece's sides start 0.25 m higher
    c, s = np.cos(0.7), np.sin(0.7)
    turn = np.array([[c, -s], [s, c]])

    def move(p: np.ndarray) -> np.ndarray:
        out: np.ndarray = p @ turn.T + [4.0, 1.0]
        return out

    start = (np.vstack([right[-20:], left[:20]]), move(np.vstack([right[-20:], left[:20]])))
    m = fit_edges(
        [top, right, left],
        [move(top), move(right[short]), move(left[: len(left) - 5])],
        start=start,
    )
    assert m.deviation <= 1e-3 and not m.mirrored
    np.testing.assert_allclose(m.apply(move(right[short])), right[short], atol=1e-6)


def test_clip_and_wrap_helpers() -> None:
    square = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 2.0], [0.0, 2.0]])
    low = clip_below(square, 0.5)
    assert low[:, 1].max() == pytest.approx(0.5) and len(low) == 4
    lines = wrap_list("cut", [f"piece-{k}" for k in range(30)], width=40)
    assert len(lines) > 3 and all(len(line) <= 44 for line in lines)
    assert "".join(lines).count("piece-") == 30
