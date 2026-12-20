"""The envelope profile drawn with anchors and tangent handles in the gore editor."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QComboBox

from envelopelab.geometry.profile_editing import profile_deviation
from envelopelab.project.gore_design import (
    AnchorLayout,
    design_profile,
    profile_layout,
    standard_gore_design,
)
from envelopelab.project.session import ProjectSession
from envelopelab_app.main_window import MainWindow


def _anchors(window: MainWindow) -> ProjectSession:
    session = window.new_project(standard_gore_design("anchors", 2600.0, 17.0, 18.0, 16, 8))
    editor = window.gore_editor
    index = editor.interpolation.findData("anchors")
    editor.interpolation.setCurrentIndex(index)
    editor.interpolation.activated.emit(index)
    return session


def _layout(session: ProjectSession) -> AnchorLayout:
    assert session.design.gores is not None
    layout = profile_layout(session.design.gores)
    assert isinstance(layout, AnchorLayout)
    return layout


def test_switching_to_anchors_keeps_the_profile(window: MainWindow) -> None:
    session = window.new_project(standard_gore_design("anchors", 2600.0, 17.0, 18.0, 16, 8))
    before = design_profile(session.design)
    editor = window.gore_editor
    index = editor.interpolation.findData("anchors")
    editor.interpolation.setCurrentIndex(index)
    editor.interpolation.activated.emit(index)
    assert session.design.gores is not None
    assert session.design.gores.profile_interpolation == "anchors"
    assert profile_deviation(before, design_profile(session.design)) < 1e-5
    # The table has a kind for every point; no handles are shown until points are picked.
    assert editor.points_table.columnCount() == 3
    assert isinstance(editor.points_table.cellWidget(3, 2), QComboBox)
    assert editor.canvas.tangents == {}


def test_selected_points_show_their_handles_and_a_drag_reshapes_the_curve(
    window: MainWindow, qtbot: object
) -> None:
    session = _anchors(window)
    canvas = window.gore_editor.canvas
    canvas.select([4])
    # Point 4 and its neighbours show their handles (all of them have two here).
    assert {(4, "in"), (4, "out"), (3, "out"), (5, "in")} <= set(canvas.tangents)
    before = design_profile(session.design)
    handle = canvas.tangents[(4, "out")]
    start = handle.scenePos()
    canvas.begin_tangent(handle)
    canvas.tangent_to(QPointF(start.x() + 0.8, start.y() - 0.5))
    # The preview reshapes the curve; nothing is committed yet.
    assert "Handle of point 5" not in session.stack.history()
    canvas.end_tangent()
    qtbot.waitUntil(lambda: profile_deviation(before, design_profile(session.design)) > 1e-3)  # type: ignore[attr-defined]
    h = _layout(session).handles[4]
    hin, hout = np.asarray(h.handle_in), np.asarray(h.handle_out)
    assert float(hin[0] * hout[1] - hin[1] * hout[0]) == pytest.approx(0.0, abs=1e-9)
    assert canvas.selected_indices() == [4]  # kept across the refresh
    session.undo()
    assert profile_deviation(before, design_profile(session.design)) < 1e-9


def test_point_kind_and_span_shape_from_the_table_and_menu(window: MainWindow) -> None:
    session = _anchors(window)
    editor = window.gore_editor
    combo = editor.points_table.cellWidget(3, 2)
    assert isinstance(combo, QComboBox)
    combo.setCurrentIndex(combo.findData("corner"))
    combo.activated.emit(combo.currentIndex())
    assert _layout(session).handles[3].kind == "corner"
    assert "corner" in editor.canvas.handles[3].toolTip()
    editor.canvas.anchorKindChosen.emit([3], "symmetric")
    assert _layout(session).handles[3].kind == "symmetric"
    editor.canvas.spanChosen.emit(5, "straight")
    layout = _layout(session)
    assert layout.handles[5].handle_out == layout.handles[6].handle_in == (0.0, 0.0)
    editor.canvas.spanChosen.emit(5, "curved")
    assert _layout(session).handles[5].handle_out != (0.0, 0.0)


def test_points_dragged_with_anchors_carry_their_handles(window: MainWindow, qtbot: object) -> None:
    session = _anchors(window)
    canvas = window.gore_editor.canvas
    before = _layout(session).handles[6]
    canvas.select([6])
    point = canvas.handles[6]
    start = point.scenePos()
    canvas.begin_drag(point, start, toggle=False)
    canvas.drag_to(QPointF(start.x() + 0.3, start.y()))
    tangent = canvas.tangents[(6, "out")]
    assert tangent.pos().x() == pytest.approx(start.x() + 0.3 + before.handle_out[0])
    canvas.end_drag()
    qtbot.waitUntil(lambda: session.stack.can_undo)  # type: ignore[attr-defined]
    assert _layout(session).handles[6].handle_out == pytest.approx(before.handle_out)
