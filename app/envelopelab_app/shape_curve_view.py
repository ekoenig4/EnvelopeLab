"""A revolved shape's profile as anchors and handles (ADR-0077): the shared curve editor
(:class:`envelopelab_app.curve_editor.CurveEditor`) with the shape's horizontal splits
(green, dragged along the outline) and its concave parts (amber, ADR-0075) on top.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QMouseEvent, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsSimpleTextItem,
)

from envelopelab_app.curve_editor import CurveEditor
from envelopelab_app.shape_profile_view import (
    CONCAVE_COLOR,
    HANDLE_RADIUS,
    PICK_DISTANCE,
    SNAP_PIXELS,
    SPLIT_COLOR,
    ConcaveMarks,
)


class ShapeCurveView(CurveEditor):
    """See module docstring. ``splitDropped(index, rho, zeta)``: a split let go there, m."""

    splitDropped = Signal(int, float, float)  # noqa: N815

    def __init__(self) -> None:
        super().__init__(mirror=True)
        self.setObjectName("shapeCurveView")
        self.splits: list[tuple[float, float]] = []
        self.concave: list[ConcaveMarks] = []
        self._extra: list[QGraphicsItem] = []
        self._split_drag = -1
        pen = QPen(QColor(SPLIT_COLOR), 2.0, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self._split_lines = self.scene().addPath(QPainterPath(), pen)
        concave = QPen(QColor(CONCAVE_COLOR), 6.0)
        concave.setCosmetic(True)
        concave.setCapStyle(Qt.PenCapStyle.FlatCap)
        self._concave_path = self.scene().addPath(QPainterPath(), concave)
        self._concave_path.setZValue(-1)

    def set_splits(self, splits: np.ndarray) -> None:
        """Show the splits ((rho, zeta) on the outline, m)."""
        self.splits = [(float(r), float(z)) for r, z in np.asarray(splits).reshape(-1, 2)]
        self._draw()

    def set_concave(self, parts: Sequence[ConcaveMarks]) -> None:
        """Show the concave parts (each its stretch and its marked points)."""
        self.concave = [(np.asarray(o, dtype=np.float64).reshape(-1, 2), list(p)) for o, p in parts]
        self._draw()

    def snap_targets(self) -> list[tuple[float, float]]:
        """The concave parts' marked points a dragged split snaps onto, m."""
        return [(r, z) for _o, pts in self.concave for r, z, _t in pts]

    # -- drawing -----------------------------------------------------------------------
    def _draw(self) -> None:
        super()._draw()
        if not hasattr(self, "_extra"):
            return  # the base class draws once while it is being set up
        for item in self._extra:
            self.scene().removeItem(item)
        self._extra = []
        lines = QPainterPath()
        for r, z in self.splits:
            lines.moveTo(-r, -z)
            lines.lineTo(r, -z)
        self._split_lines.setPath(lines)
        stretch = QPainterPath()
        for outline, _pts in self.concave:
            for side in (1.0, -1.0):
                for k, (r, z) in enumerate(outline):
                    (stretch.lineTo if k else stretch.moveTo)(QPointF(side * r, -z))
        self._concave_path.setPath(stretch)
        for k, (r, z) in enumerate(self.splits):
            dot = QGraphicsEllipseItem(
                -HANDLE_RADIUS, -HANDLE_RADIUS, 2 * HANDLE_RADIUS, 2 * HANDLE_RADIUS
            )
            dot.setPen(QPen(QColor("white"), 1.5))
            dot.setBrush(QBrush(QColor(SPLIT_COLOR)))
            dot.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            dot.setPos(QPointF(-r, -z))  # on the mirror side, clear of the anchors
            dot.setZValue(10)
            dot.setToolTip(f"split {k + 1}: drag along the outline")
            self.scene().addItem(dot)
            self._extra.append(dot)
        path = self.shown()
        if path is not None:
            top = float(path.sample(8)[:, 1].max())
            heights = [0.0, *(z for _r, z in self.splits), top]
            for k in range(len(heights) - 1):
                label = QGraphicsSimpleTextItem(chr(ord("A") + k))
                label.setBrush(QBrush(QColor(SPLIT_COLOR)))
                label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                label.setPos(QPointF(0.0, -0.5 * (heights[k] + heights[k + 1])))
                self.scene().addItem(label)
                self._extra.append(label)
        for _outline, pts in self.concave:
            for r, z, tip in pts:
                mark = QGraphicsRectItem(-4.0, -4.0, 8.0, 8.0)
                mark.setRotation(45.0)
                mark.setPen(QPen(QColor("black"), 1.0))
                mark.setBrush(QBrush(QColor(CONCAVE_COLOR)))
                mark.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                mark.setZValue(13)
                mark.setToolTip(tip)
                mark.setPos(QPointF(-r, -z))
                self.scene().addItem(mark)
                self._extra.append(mark)

    # -- split drags -------------------------------------------------------------------
    def split_at(self, at: QPointF) -> int | None:
        """The split whose dot (on the mirror side) is under ``at`` (px), if any."""
        for k, (r, z) in enumerate(self.splits):
            p = self._px(-r, z)
            if math.hypot(p.x() - at.x(), p.y() - at.y()) <= PICK_DISTANCE:
                return k
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        k = self.split_at(event.position()) if event.button() == Qt.MouseButton.LeftButton else None
        if k is not None:
            self._split_drag = k
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        path = self.shown()
        if self._split_drag < 0 or path is None:
            super().mouseMoveEvent(event)
            return
        x, y = self._metres(event.position())
        curve = path.sample(32)
        k = int(np.argmin(np.hypot(curve[:, 0] - abs(x), curve[:, 1] - y)))
        at = (float(curve[k, 0]), float(curve[k, 1]))
        here = self._px(at[0], at[1])
        for sr, sz in self.snap_targets():
            p = self._px(sr, sz)
            if math.hypot(p.x() - here.x(), p.y() - here.y()) <= SNAP_PIXELS:
                at = (sr, sz)
                break
        self.splits[self._split_drag] = at
        self._draw()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._split_drag < 0:
            super().mouseReleaseEvent(event)
            return
        k, self._split_drag = self._split_drag, -1
        r, z = self.splits[k]
        self.splitDropped.emit(k, r, z)
