"""Zooming and panning the profile editors while editing (wheel, middle drag, F, Fit)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsView
from pytestqt.qtbot import QtBot

from envelopelab.curves import fit_polyline
from envelopelab.curves.bezier import move_anchors
from envelopelab_app.curve_editor import CurveEditor
from envelopelab_app.main_window import MainWindow
from envelopelab_app.shape_profile_view import ShapeProfileView


def _wheel(view: QGraphicsView, at: QPoint, notches: float) -> None:
    pos = QPointF(at)
    event = QWheelEvent(
        pos,
        QPointF(view.viewport().mapToGlobal(at)),
        QPoint(0, 0),
        QPoint(0, int(120 * notches)),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view.viewport(), event)


def _scale(view: QGraphicsView) -> float:
    return float(view.transform().m11())


@pytest.fixture
def curve(qtbot: QtBot) -> CurveEditor:
    t = np.linspace(0.0, math.pi, 200)
    e = CurveEditor(mirror=True)
    qtbot.addWidget(e)
    e.resize(500, 500)
    e.show()
    e.set_path(fit_polyline(np.column_stack([np.cos(t), np.sin(t)]), 1e-4), fit=True)
    return e


def test_the_wheel_zooms_about_the_pointer_and_edits_keep_the_zoom(curve: CurveEditor) -> None:
    fitted = _scale(curve)
    at = QPoint(300, 200)
    before = curve.mapToScene(at)
    _wheel(curve, at, 3)
    assert curve.zoomed and _scale(curve) == pytest.approx(fitted * 1.2**3, rel=1e-6)
    after = curve.mapToScene(at)
    assert abs(after.x() - before.x()) < 0.02 and abs(after.y() - before.y()) < 0.02
    # An edit (the host sets the new path and asks for a fit) keeps the zoomed view.
    assert curve.path is not None
    curve.set_path(move_anchors(curve.path, [1], 0.05, 0.0), fit=True)
    assert _scale(curve) == pytest.approx(fitted * 1.2**3, rel=1e-6)
    # F shows the whole curve again, and edits refit again.
    QTest.keyClick(curve, Qt.Key.Key_F)
    assert not curve.zoomed and _scale(curve) == pytest.approx(fitted, rel=0.05)
    # Zoom stays within its range.
    for _ in range(80):
        _wheel(curve, at, 1)
    assert curve.zoom_factor == pytest.approx(curve.ZOOM_RANGE[1])


def test_a_middle_drag_pans_and_the_left_button_still_edits(curve: CurveEditor) -> None:
    _wheel(curve, QPoint(250, 250), 4)
    centre = QPoint(250, 250)
    before = curve.mapToScene(centre)
    QTest.mousePress(
        curve.viewport(), Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, centre
    )
    QTest.mouseMove(curve.viewport(), centre + QPoint(60, -40))
    QTest.mouseRelease(
        curve.viewport(),
        Qt.MouseButton.MiddleButton,
        Qt.KeyboardModifier.NoModifier,
        centre + QPoint(60, -40),
    )
    after = curve.mapToScene(centre)
    assert after.x() < before.x() and after.y() > before.y()  # the drawing followed the drag
    assert curve.path is not None and curve.selected == []
    # Zoomed in, an anchor is still picked and dragged with the left button.
    a = curve.path.anchors[1]
    start = curve._px(*a.point).toPoint()
    curve.centerOn(QPointF(a.point[0], -a.point[1]))
    start = curve._px(*a.point).toPoint()
    QTest.mousePress(
        curve.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
    )
    QTest.mouseMove(curve.viewport(), start + QPoint(20, 0))
    QTest.mouseRelease(
        curve.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        start + QPoint(20, 0),
    )
    moved = curve.path.anchors[1].point[0] - a.point[0]
    # 20 px at the zoomed scale is a small move in metres.
    assert 0.0 < moved < 20.0 / (_scale(curve) * 0.9)


def test_the_point_profile_editor_zooms_and_keeps_its_view(qtbot: QtBot) -> None:
    view = ShapeProfileView()
    qtbot.addWidget(view)
    view.resize(400, 400)
    view.show()
    profile = [(0.44, 0.0), (0.30, 1.2), (0.30, 1.55), (0.55, 1.85), (0.6, 2.15), (0.0, 2.7)]
    curve = np.asarray(profile)
    view.set_shape(profile, True, curve, np.zeros((0, 2)))
    fitted = _scale(view)
    _wheel(view, QPoint(200, 150), 2)
    zoomed = _scale(view)
    assert zoomed == pytest.approx(fitted * 1.44, rel=1e-6)
    view.set_shape(profile, True, curve, np.zeros((0, 2)))  # after an edit
    assert _scale(view) == pytest.approx(zoomed)
    view.fit_button.click()
    assert not view.zoomed and _scale(view) == pytest.approx(fitted, rel=1e-6)


def test_the_envelope_profile_canvas_zooms_and_keeps_its_view(gore_window: MainWindow) -> None:
    canvas = gore_window.gore_editor.canvas
    canvas.resize(500, 500)
    canvas.fit_view()
    fitted = _scale(canvas)
    _wheel(canvas, QPoint(250, 250), 3)
    zoomed = _scale(canvas)
    assert canvas.zoomed and zoomed == pytest.approx(fitted * 1.2**3, rel=1e-6)
    session = gore_window.controller.session
    assert session is not None
    payload = float(session.design.operating.payload_mass or 0.0) + 10.0
    session.set_design_value(("operating", "payload_mass"), payload)
    QApplication.processEvents()
    assert _scale(canvas) == pytest.approx(zoomed)
    QTest.keyClick(canvas, Qt.Key.Key_F)
    assert not canvas.zoomed
