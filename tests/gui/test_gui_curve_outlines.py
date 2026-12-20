"""Appliqué and crown-cap outlines edited as anchors and handles (ADR-0080)."""

from __future__ import annotations

import numpy as np

from envelopelab.curves.bezier import move_anchors
from envelopelab_app.main_window import MainWindow


def _choose(combo: object, data: str) -> None:
    index = combo.findData(data)  # type: ignore[attr-defined]
    combo.setCurrentIndex(index)  # type: ignore[attr-defined]


def test_an_overlay_turns_into_a_curve_and_its_anchors_are_edited(
    gore_window: MainWindow,
) -> None:
    gore_window.set_mode("shapes")
    panel = gore_window.shapes
    session = gore_window.controller.session
    assert session is not None
    assert panel.add_overlay() is not None
    editor = panel.overlay_editor
    editor.changed.emit({"outline": "ellipse", "width": 0.8, "height": 0.5}, False)
    depth = session.stack.index
    _choose(editor.kind, "curve")
    (spec,) = session.state.overlays
    assert spec.outline == "curve" and spec.curve is not None and len(spec.curve.anchors) == 4
    assert session.stack.index == depth + 1
    assert not editor.curve_box.isHidden() and not editor.width_box.isEnabled()
    path = editor.curve_view.path
    assert path is not None and path.closed
    # An anchor dragged out: one undo step, the patch laid out again.
    editor.curve_view.curveChanged.emit(move_anchors(path, [0], 0.1, 0.0))
    (spec,) = session.state.overlays
    assert spec.curve is not None and spec.curve.anchors[0].point[0] > 0.45
    assert session.stack.index == depth + 2 and "lies over" in editor.info.text()
    # A curve that crosses itself is refused and the stored one shown again.
    bad = move_anchors(editor.curve_view.path, [0], -1.2, 0.0)  # type: ignore[arg-type]
    editor.curve_view.curveChanged.emit(bad)
    assert session.stack.index == depth + 2 and "crosses itself" in editor.info.text()
    # The scale dial scales the curve.
    editor.scale_dial.setValue(100)
    editor._scale_done()
    gore_window.controller.flush_live()
    (bigger,) = session.state.overlays
    assert bigger.curve is not None
    assert bigger.curve.anchors[1].point[1] == 2.0 * spec.curve.anchors[1].point[1]
    # Back to an ellipse: the curve is dropped.
    _choose(editor.kind, "ellipse")
    (spec,) = session.state.overlays
    assert spec.outline == "ellipse" and spec.curve is None and editor.curve_box.isHidden()


def test_a_symmetric_polygon_keeps_its_axes_as_a_curve(gore_window: MainWindow) -> None:
    gore_window.set_mode("shapes")
    panel = gore_window.shapes
    session = gore_window.controller.session
    assert session is not None
    assert panel.add_overlay() is not None
    editor = panel.overlay_editor
    editor.changed.emit(
        {"outline": "polygon", "symmetry": 4, "points": [[0.0, 0.4], [-0.15, 0.15]]}, False
    )
    _choose(editor.kind, "curve")
    (spec,) = session.state.overlays
    assert spec.outline == "curve" and spec.symmetry == 4
    assert spec.curve is not None and not spec.curve.closed
    assert "mirror axes" in editor.curve_label.text()
    # The ends stay on their axes when dragged off them.
    path = editor.curve_view.path
    assert path is not None and editor.curve_view.constrain is not None
    kept = editor.curve_view.constrain(move_anchors(path, [0], 0.05, 0.0))
    assert abs(kept.anchors[0].point[0]) < 1e-9


def test_a_cap_outline_turns_into_a_curve_and_is_edited(gore_window: MainWindow) -> None:
    gore_window.show_panel("shapes")
    panel = gore_window.shapes
    panel.add_shape("dome")
    assert gore_window.controller.shapes.wait(120_000)
    panel.set_crown_shape({"kind": "ellipse", "width": 0.2, "length": 0.12, "turn_deg": 20.0})
    index = panel.cap_kind.findData("curve")
    panel.cap_kind.setCurrentIndex(index)
    panel.cap_kind.activated.emit(index)
    assert gore_window.controller.shapes.wait(120_000)
    spec = panel.spec()
    assert spec is not None and spec.crown_shape is not None
    assert spec.crown_shape.kind == "curve" and spec.crown_shape.curve is not None
    assert not panel.cap_curve_row.isHidden()
    result = gore_window.controller.shapes.result(spec.name)
    assert result is not None and result.design is not None, result
    assert not [c.name for c in result.design.checks if c.severity == "error" and not c.passed]
    cap = panel.meeting_pad.cap
    assert cap is not None and np.isfinite(cap).all()
    # An anchor moved out in the curve editor.
    path = panel.cap_curve.path
    assert path is not None and path.closed
    panel.cap_curve.curveChanged.emit(move_anchors(path, [0], 0.02, 0.0))
    spec = panel.spec()
    assert spec is not None and spec.crown_shape is not None and spec.crown_shape.curve is not None
    assert spec.crown_shape.curve.anchors[0].point != path.anchors[0].point
