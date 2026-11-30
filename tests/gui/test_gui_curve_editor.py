"""The shared curve editor (ADR-0076): mouse edits of anchors and handles, tools."""

from __future__ import annotations

import math

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton
from pytestqt.qtbot import QtBot

from envelopelab.curves import BezierPath, fit_polyline
from envelopelab.curves.bezier import set_anchor
from envelopelab.curves.fit import deviation
from envelopelab_app.curve_editor import CurveEditor, CurveTools


def _arc() -> BezierPath:
    t = np.linspace(0.0, math.pi, 200)
    return fit_polyline(np.column_stack([np.cos(t), np.sin(t)]), 1e-4)


@pytest.fixture
def editor(qtbot: QtBot) -> CurveEditor:
    e = CurveEditor(mirror=True)
    qtbot.addWidget(e)
    e.resize(500, 500)
    e.show()
    e.set_path(_arc(), fit=True)
    return e


def _px(e: CurveEditor, x: float, y: float) -> QPoint:
    return e._px(x, y).toPoint()


def test_dragging_an_anchor_moves_it_and_its_handles(editor: CurveEditor, qtbot: QtBot) -> None:
    got: list[BezierPath] = []
    editor.curveChanged.connect(got.append)
    path = editor.path
    assert path is not None
    k = 1
    ax, ay = path.anchors[k].point
    start = _px(editor, ax, ay)
    end = start + QPoint(30, 0)
    QTest.mousePress(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
    )
    QTest.mouseMove(editor.viewport(), end)
    QTest.mouseRelease(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
    )
    assert editor.selected == [k] and len(got) == 1
    moved = got[0]
    dx = moved.anchors[k].point[0] - ax
    assert dx > 0.0 and moved.anchors[k].point[1] == pytest.approx(ay, abs=0.02)
    assert moved.anchors[k].handle_out == path.anchors[k].handle_out  # carried along
    assert moved.anchors[0] == path.anchors[0]  # no soft radius: the others stay


def test_a_handle_drag_turns_a_smooth_anchors_other_handle(editor: CurveEditor) -> None:
    path = editor.path
    assert path is not None
    editor.select([1])
    a = path.anchors[1]
    hx, hy = a.point[0] + a.handle_out[0], a.point[1] + a.handle_out[1]
    start = _px(editor, hx, hy)
    assert editor.handle_at(QPointF(start)) == (1, "out")
    end = start + QPoint(0, -25)
    QTest.mousePress(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
    )
    QTest.mouseMove(editor.viewport(), end)
    QTest.mouseRelease(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
    )
    b = editor.path.anchors[1] if editor.path is not None else a
    hin, hout = np.asarray(b.handle_in), np.asarray(b.handle_out)
    assert not np.allclose(hout, a.handle_out)
    assert abs(hin[0] * hout[1] - hin[1] * hout[0]) < 1e-9 and hin @ hout < 0


def test_box_select_insert_delete_and_snap(editor: CurveEditor) -> None:
    path = editor.path
    assert path is not None
    n = len(path.anchors)
    # A box round the whole drawing selects every anchor.
    corner_a = QPoint(2, 2)
    corner_b = QPoint(editor.viewport().width() - 2, editor.viewport().height() - 2)
    QTest.mousePress(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, corner_a
    )
    QTest.mouseMove(editor.viewport(), corner_b)
    QTest.mouseRelease(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, corner_b
    )
    assert editor.selected == list(range(n))
    # Double-click the curve between two anchors: one more, the curve unchanged.
    k, t = 0, 0.5
    q = path.evaluate(k, [t])[0]
    QTest.mouseDClick(
        editor.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        _px(editor, *q),
    )
    after = editor.path
    assert after is not None and len(after.anchors) == n + 1
    assert deviation(after, path.sample(64)) < 1e-4
    # Delete removes the selected (the new) anchor: back to n, within the tolerance.
    QTest.keyClick(editor, Qt.Key.Key_Delete)
    assert editor.path is not None and len(editor.path.anchors) == n
    assert deviation(editor.path, path.sample(64)) < 1e-3
    # A dragged anchor snaps onto a snap point within reach.
    editor.snap_points = [(0.0, 1.3)]
    top = int(np.argmax(editor.path.points[:, 1]))
    start = _px(editor, *editor.path.anchors[top].point)
    end = _px(editor, 0.004, 1.296)
    QTest.mousePress(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start
    )
    QTest.mouseMove(editor.viewport(), end)
    QTest.mouseRelease(
        editor.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end
    )
    assert editor.path.anchors[top].point == pytest.approx((0.0, 1.3))


def test_constraints_and_tools(editor: CurveEditor, qtbot: QtBot) -> None:
    tools = CurveTools(editor)
    qtbot.addWidget(tools)

    def base_on_axis(p: BezierPath) -> BezierPath:  # the host's rule: the last end on x = 0
        return set_anchor(p, len(p.anchors) - 1, (0.0, p.anchors[-1].point[1]))

    editor.constrain = base_on_axis
    editor.select([len(editor.path.anchors) - 1])  # type: ignore[union-attr]
    moved = editor.moved_anchors(0.2, 0.1)
    assert moved.anchors[-1].point[0] == 0.0  # held on the axis
    # Kinds and spans.
    editor.select([1])
    tools.kind.setCurrentIndex(3)
    tools._kind_chosen(3)  # corner
    assert editor.path is not None and editor.path.anchors[1].kind == "corner"
    editor.select([0, 1])
    editor.shape_spans(True)
    assert editor.path.is_straight(0)
    # Scale the whole curve by 200 % (without the host's rule, which would pin the end).
    editor.constrain = None
    editor.select([])
    before = editor.path.length()
    tools.sx.setValue(200.0)
    tools.sy.setValue(200.0)
    tools._transform()
    assert editor.path.length() == pytest.approx(2.0 * before, rel=1e-9)
    # Simplify: a densely anchored curve comes back with fewer anchors.
    dense = fit_polyline(editor.path.sample(16), 1e-6)
    editor.set_path(dense)
    tools.tolerance.setValue(5.0)
    tools._simplify()
    assert len(editor.path.anchors) < len(dense.anchors)
    assert "anchors removed" in tools.status.text()
    tools.comb.setChecked(True)
    assert not editor._comb.path().isEmpty()


def test_anchors_are_added_and_deleted_by_buttons_and_the_right_click_menu(
    editor: CurveEditor, qtbot: QtBot
) -> None:
    tools = CurveTools(editor)
    qtbot.addWidget(tools)
    path = editor.path
    assert path is not None
    n = len(path.anchors)
    # Add anchor (nothing selected): in the middle of the longest span, shape kept.
    add_button = tools.findChild(QPushButton, "curveAddAnchor")
    delete_button = tools.findChild(QPushButton, "curveDeleteAnchor")
    assert add_button is not None and delete_button is not None
    add_button.click()
    assert editor.path is not None and len(editor.path.anchors) == n + 1
    assert deviation(editor.path, path.sample(64)) < 3e-5
    added = editor.selected
    assert len(added) == 1
    # Delete anchor removes it again.
    delete_button.click()
    assert len(editor.path.anchors) == n
    # Right-click an anchor: its kinds and Delete; right-click the curve: Add anchor here.
    a = editor.path.anchors[1]
    menu = editor.context_menu(QPointF(editor._px(*a.point)))
    assert menu is not None
    texts = [act.text() for act in menu.actions() if act.text()]
    assert "Delete anchor" in texts and "Make corner" in texts
    q = editor.path.evaluate(0, [0.5])[0]
    menu = editor.context_menu(QPointF(editor._px(*q)))
    assert menu is not None
    add = next(act for act in menu.actions() if act.text() == "Add anchor here")
    add.trigger()
    assert len(editor.path.anchors) == n + 1
    assert editor.path.anchors[editor.selected[0]].point == pytest.approx(tuple(q), abs=2e-3)
    # Empty space: no menu.
    assert editor.context_menu(QPointF(3.0, 3.0)) is None
