"""A panel row's manual outline shaped by its side as anchors (ADR-0081)."""

from __future__ import annotations

from envelopelab.curves.bezier import move_handle
from envelopelab.project.gore_design import outline_edges
from envelopelab_app.main_window import MainWindow


def test_the_side_of_a_row_is_shaped_with_anchors(gore_window: MainWindow) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    w.set_mode("patterns")
    w.patterns.regenerate()
    w.controller.select("row:B")
    panel = w.patterns
    assert not panel.side_start.isHidden() and panel.side_box.isHidden()
    depth = session.stack.index
    panel.side_start.click()
    manual = session.patterns.row("B").manual_outline
    assert manual is not None and manual.side is not None
    assert session.stack.index == depth + 1
    assert panel.side_start.isHidden() and not panel.side_box.isHidden()
    path = panel.side_view.path
    assert path is not None and not path.closed and panel.side_view.mirror
    # A handle pulled in: one undo step, both seams still one length.
    panel.side_view.curveChanged.emit(move_handle(path, 0, "out", (-0.1, 0.3)))
    manual = session.patterns.row("B").manual_outline
    assert manual is not None and manual.side is not None
    assert manual.side.anchors[0].handle_out == (-0.1, 0.3)
    edges = outline_edges(manual.points)
    assert abs(edges["left"] - edges["right"]) < 1e-12 and session.stack.index == depth + 2
    messages = " ".join(w.validation.messages())
    assert "MANUAL OVERRIDE" in messages and "vertical seam sides differ" not in messages
    # Removing the override brings the button back.
    panel.clear_override.click()
    assert session.patterns.row("B").manual_outline is None
    assert not panel.side_start.isHidden() and panel.side_box.isHidden()
