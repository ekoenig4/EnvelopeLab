"""Manual panel outlines shaped by their side as anchors and handles (ADR-0081)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from envelopelab.curves.spec import CurveSpec
from envelopelab.export.scale_model import ScaleModel, scale_patterns
from envelopelab.project import edits
from envelopelab.project.gore_design import (
    editable_outline,
    outline_edges,
    panel_rows,
    seam_mismatches,
    side_curve,
    side_outline,
)
from envelopelab.project.model import (
    PROJECT_FORMAT_VERSION,
    ManualOutline,
    dump_project,
    load_project_text,
)
from envelopelab.project.session import ProjectSession

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"


@pytest.fixture
def session() -> ProjectSession:
    return ProjectSession.open(FIXTURE)


def _row(session: ProjectSession, letter: str = "B") -> object:
    return next(r for r in panel_rows(session.design, session.patterns) if r.label == letter)


def test_the_generated_side_becomes_anchors_drawn_the_same(session: ProjectSession) -> None:
    for row in panel_rows(session.design, session.patterns):
        curve = side_curve(row)
        assert not curve.closed
        edges = outline_edges(side_outline(curve))
        # Within the 0.5 mm fit tolerance along the seam; the corners exact.
        assert edges["right"] == pytest.approx(row.side_length, abs=5e-4)
        assert edges["top"] == pytest.approx(row.top_seam_length, abs=1e-6)
        assert edges["bottom"] == pytest.approx(row.bottom_seam_length, abs=1e-6)


def test_the_left_side_mirrors_the_right(session: ProjectSession) -> None:
    curve = side_curve(_row(session))  # type: ignore[arg-type]
    bulged = curve.model_copy(
        update={
            "anchors": [
                curve.anchors[0].model_copy(update={"handle_out": (0.3, 0.4)}),
                *curve.anchors[1:],
            ]
        }
    )
    points = side_outline(bulged)
    k = len(points) // 2
    for (xr, yr), (xl, yl) in zip(points[:k], reversed(points[k:]), strict=True):
        assert (xl, yl) == (-xr, yr)
    edges = outline_edges(points)
    assert edges["left"] == pytest.approx(edges["right"], abs=1e-12)


def test_a_side_must_rise_and_stay_on_its_side() -> None:
    down = CurveSpec.model_validate(
        {"anchors": [{"point": (0.5, 2.0)}, {"point": (0.4, 0.0)}], "closed": False}
    )
    with pytest.raises(ValueError, match="runs up"):
        side_outline(down)
    across = CurveSpec.model_validate(
        {"anchors": [{"point": (0.5, 0.0)}, {"point": (-0.1, 2.0)}], "closed": False}
    )
    with pytest.raises(ValueError, match="centreline"):
        side_outline(across)
    with pytest.raises(ValueError, match="open curve"):
        ManualOutline.model_validate(
            {
                "points": [(0, 0), (1, 0), (1, 1), (0, 1)],
                "created": "2026-01-01T00:00:00Z",
                "side": {"anchors": [{"point": (0, 0)}, {"point": (1, 1)}], "closed": True},
            }
        )


def test_set_manual_side_overrides_the_row_and_keeps_the_seams_matched(
    session: ProjectSession,
) -> None:
    assert edits.set_manual_side(session, "B")
    manual = session.patterns.row("B").manual_outline
    assert manual is not None and manual.side is not None
    assert not edits.set_manual_side(session, "B")  # already shaped by anchors
    assert seam_mismatches(panel_rows(session.design, session.patterns), session.patterns) == []
    # The waist pulled in by its handle: still no vertical seam mismatch (mirrored).
    side = manual.side.model_dump(mode="json")
    side["anchors"][0]["handle_out"] = [-0.2, 0.3]
    assert edits.set_manual_side(session, "B", side)
    manual = session.patterns.row("B").manual_outline
    assert manual is not None and manual.side is not None
    edges = outline_edges(manual.points)
    assert edges["left"] == pytest.approx(edges["right"], abs=1e-12)
    findings = seam_mismatches(panel_rows(session.design, session.patterns), session.patterns)
    assert not [f for f in findings if "vertical" in f.message]
    # Points dragged by hand drop the side; undo brings it back.
    assert edits.set_manual_outline(session, "B", manual.points)
    assert session.patterns.row("B").manual_outline.side is None  # type: ignore[union-attr]
    session.undo()
    assert session.patterns.row("B").manual_outline.side is not None  # type: ignore[union-attr]
    with pytest.raises(ValueError):
        edits.set_manual_side(session, "B", {"anchors": [{"point": (0.5, 2)}, {"point": (0.5, 0)}]})


def test_a_point_override_starts_its_side_from_its_points(session: ProjectSession) -> None:
    row = _row(session)
    points = editable_outline(row, 5)  # type: ignore[arg-type]
    assert edits.set_manual_outline(session, "B", points)
    assert edits.set_manual_side(session, "B")
    manual = session.patterns.row("B").manual_outline
    assert manual is not None and manual.side is not None and len(manual.side.anchors) == 5
    assert [a.point for a in manual.side.anchors] == [
        pytest.approx(p, abs=1e-6) for p in points[:5]
    ]


def test_the_side_survives_save_and_load_and_scales(session: ProjectSession) -> None:
    assert edits.set_manual_side(session, "B")
    points = editable_outline(_row(session, "C"))  # type: ignore[arg-type]
    assert edits.set_manual_outline(session, "C", points)
    text = dump_project(session.project)
    raw = json.loads(text)
    assert raw["format_version"] == PROJECT_FORMAT_VERSION == 17
    rows = raw["state"]["patterns"]["rows"]
    assert "side" in rows["B"]["manual_outline"] and "side" not in rows["C"]["manual_outline"]
    back = load_project_text(text)
    assert back.state.patterns.row("B").manual_outline == session.patterns.row("B").manual_outline
    small = scale_patterns(session.patterns, ScaleModel(10.0)).row("B").manual_outline
    big = session.patterns.row("B").manual_outline
    assert small is not None and small.side is not None and big is not None
    assert big.side is not None
    assert small.side.anchors[-1].point == pytest.approx(
        tuple(0.1 * v for v in big.side.anchors[-1].point)
    )
