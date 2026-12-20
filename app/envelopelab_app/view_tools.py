"""Shared navigation tools of the 2D views: a Fit button in the view's corner.

Every 2D drawing (gore map, envelope panels, cut pieces, patterns) pans with a left drag
on empty space or a middle or right drag, zooms with the wheel, and resets with a double
click or this button. The profile editors, whose left button edits, zoom and pan with
:class:`ZoomPan` (wheel, middle drag, + / - / F keys and the Fit button).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QGraphicsView, QToolButton, QWidget

#: Distance of the Fit button from the view's top-right corner, px.
FIT_INSET = 6


class FitButton(QToolButton):
    """A small **Fit** button kept in the top-right corner of ``view``; clicking it calls
    ``fit`` (show the whole drawing again)."""

    def __init__(self, view: QWidget, fit: Callable[[], object], tip: str = "") -> None:
        super().__init__(view)
        self.setObjectName("fitView")
        self.setText("⤢ Fit")
        self.setToolTip(tip or "Show the whole drawing again (or double click the view)")
        self.setAutoRaise(False)
        self.clicked.connect(lambda _checked=False: fit())
        view.installEventFilter(self)
        self._place()
        self.show()

    def _place(self) -> None:
        view = self.parentWidget()
        if view is None:
            return
        self.adjustSize()
        self.move(view.width() - self.width() - FIT_INSET, FIT_INSET)
        self.raise_()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt API)
        if watched is self.parentWidget() and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            self._place()
        return super().eventFilter(watched, event)


class ZoomPan:
    """Zoom and pan for a profile editor (a ``QGraphicsView`` whose left button edits).

    Mixed in before ``QGraphicsView``: the wheel (or a touchpad scroll) zooms about the
    pointer, a middle drag pans, ``+``/``-`` zoom about the middle and ``F`` (or the Fit
    button, or a double click on empty space) shows the whole drawing again. While the
    view is zoomed (:attr:`zoomed`) the editor's own refits (after every edit) are
    skipped, so the view stays where the builder put it; Fit hands it back.

    The class calls :meth:`setup_zoom` once, :meth:`zoom_event` / :meth:`pan_press` /
    :meth:`pan_move` / :meth:`pan_release` / :meth:`zoom_key` from its event handlers, and
    :meth:`fitted` from its own fit, which draws the whole drawing.
    """

    #: Zoom factor per wheel notch (source: assumed; as the other 2D views).
    ZOOM_STEP = 1.2
    #: Least and largest zoom relative to the fitted view (source: assumed: from half
    #: the drawing to a few millimetres of a profile several metres tall).
    ZOOM_RANGE = (0.5, 500.0)

    zoomed: bool = False
    zoom_factor: float = 1.0
    _pan_from: Any = None

    def setup_zoom(self, fit: Callable[[], object], tip: str = "") -> None:
        """Hide the scroll bars and add the Fit button (calling ``fit``)."""
        view = cast("QGraphicsView", self)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        view.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self._zoom_fit = fit
        self.fit_button = FitButton(
            view, self.fit_view, tip or "Show the whole profile again (or press F)"
        )

    def fit_view(self) -> None:
        """Show the whole drawing again (and follow the editor's refits again)."""
        self.zoomed = False
        self.zoom_factor = 1.0
        self._zoom_fit()

    def fitted(self) -> None:
        """The editor has just fitted the whole drawing: the zoom starts from here."""
        self.zoomed = False
        self.zoom_factor = 1.0

    def zoom_by(self, factor: float, at: QPointF | None = None) -> None:
        """Zoom by ``factor`` keeping the drawing point under ``at`` (viewport px; default
        its middle) still."""
        view = cast("QGraphicsView", self)
        lo, hi = self.ZOOM_RANGE
        factor = min(max(self.zoom_factor * factor, lo), hi) / self.zoom_factor
        if factor == 1.0:
            return
        if not self.zoomed:
            # Room to pan round the drawing once zoomed.
            r = view.sceneRect()
            pad = 50.0 * max(r.width(), r.height(), 1e-3)
            view.setSceneRect(r.adjusted(-pad, -pad, pad, pad))
            view.centerOn(r.center())
            self.zoomed = True
        port = view.viewport().rect()
        at = QPointF(port.center()) if at is None else at
        before = view.mapToScene(at.toPoint())
        view.scale(factor, factor)
        self.zoom_factor *= factor
        shift = QPointF(view.mapFromScene(before)) - at
        self._scroll(shift.x(), shift.y())

    def _scroll(self, dx: float, dy: float) -> None:
        view = cast("QGraphicsView", self)
        h, v = view.horizontalScrollBar(), view.verticalScrollBar()
        h.setValue(h.value() + int(round(dx)))
        v.setValue(v.value() + int(round(dy)))

    def zoom_event(self, event: QWheelEvent) -> None:
        """Wheel or touchpad scroll: zoom about the pointer."""
        steps = event.angleDelta().y() / 120.0 or event.pixelDelta().y() / 120.0
        if steps:
            self.zoom_by(self.ZOOM_STEP**steps, event.position())
        event.accept()

    def pan_press(self, event: QMouseEvent) -> bool:
        """A middle press starts a pan (True: the event is taken)."""
        if event.button() != Qt.MouseButton.MiddleButton:
            return False
        if not self.zoomed:  # panning needs room round the drawing
            self.zoom_by(1.0 + 1e-9)
        self._pan_from = event.position()
        cast("QGraphicsView", self).viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()
        return True

    def pan_move(self, event: QMouseEvent) -> bool:
        """Move a pan under way (True: the event is taken)."""
        if self._pan_from is None:
            return False
        d = event.position() - self._pan_from
        self._pan_from = event.position()
        self._scroll(-d.x(), -d.y())
        event.accept()
        return True

    def pan_release(self, event: QMouseEvent) -> bool:
        """End a pan (True: the event is taken)."""
        if self._pan_from is None:
            return False
        self._pan_from = None
        cast("QGraphicsView", self).viewport().unsetCursor()
        event.accept()
        return True

    def zoom_key(self, event: QKeyEvent) -> bool:
        """``+``/``-`` zoom about the middle, ``F`` fits (True: the key is taken)."""
        key = event.key()
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(self.ZOOM_STEP)
        elif key == Qt.Key.Key_Minus:
            self.zoom_by(1.0 / self.ZOOM_STEP)
        elif key == Qt.Key.Key_F:
            self.fit_view()
        else:
            return False
        event.accept()
        return True

    def keep_view_on_resize(self) -> None:
        """After a resize: show the whole drawing again unless zoomed."""
        if not self.zoomed:
            view = cast("QGraphicsView", self)
            view.fitInView(view.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
