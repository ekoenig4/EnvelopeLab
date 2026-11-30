"""Shared editor of a curve of anchors and tangent handles (ADR-0076).

One widget for every hand-edited profile and outline (revolved shapes, the envelope
profile, appliqués, crown caps): :class:`CurveEditor` draws an
:class:`envelopelab.curves.BezierPath` and edits it with the mouse, and
:class:`CurveTools` is its tool bar. The editor only turns mouse actions into new paths
with :mod:`envelopelab.curves.bezier`; the host turns ``curveChanged`` into an undoable
edit and may add its own rules (``constrain``: an end on the axis), points to snap to and
items of its own (splits) to the scene.

Mouse:

* press an anchor (square) to select it, Ctrl/Shift+press to add or remove it, press
  empty space and drag for a selection box; drag the selection to move it, with its
  neighbours within the soft radius following;
* drag a handle (round, shown for the selected anchors and their neighbours) to shape the
  curve; a smooth anchor's other handle turns with it;
* double-click the curve (or right-click it, Add anchor here; or the Add anchor button) to
  insert an anchor there (the curve does not change); press Delete (or right-click, Delete
  anchor; or the Delete anchor button) to remove the selected anchors;
* right-click an anchor to make it smooth, symmetric or a corner, or the curve to make a
  span straight or curved;
* the wheel zooms about the pointer, a middle drag pans, ``+``/``-`` zoom, and ``F``, the
  Fit button or a double click on empty space shows the whole curve again; edits do not
  refit a zoomed view.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Literal

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from envelopelab.curves import BezierPath, fit_polyline
from envelopelab.curves.bezier import (
    NODE_KINDS,
    NodeKind,
    curve_span,
    delete_anchor,
    insert_at,
    move_anchors,
    move_handle,
    rotation_matrix,
    scale_matrix,
    set_kind,
    split_span,
    straighten_span,
    transform,
)
from envelopelab.curves.fit import deviation
from envelopelab.geometry.profile_editing import FALLOFFS, Falloff
from envelopelab_app.view_tools import ZoomPan

ANCHOR_SIZE = 9.0  # px
HANDLE_SIZE = 7.0  # px
PICK = 9.0  # px: how close a press must be to an anchor, a handle or the curve
SNAP_PIXELS = 10.0  # px: a dragged anchor this close to a snap point lands on it
CURVE_COLOR = "#1f77b4"
SELECTED_COLOR = "#ff7f0e"
HANDLE_COLOR = "#7f7f7f"
COMB_COLOR = "#9467bd"

Constrain = Callable[[BezierPath], BezierPath]


class CurveEditor(ZoomPan, QGraphicsView):
    """See module docstring.

    Signals
    -------
    curveChanged(path)
        A finished edit (a drag let go, an insert, a delete, a tool): the new path.
    curveDragging(path)
        The path while a drag is under way (live views).
    selectionChanged()
        The selected anchors changed.
    """

    curveChanged = Signal(object)  # noqa: N815
    curveDragging = Signal(object)  # noqa: N815
    selectionChanged = Signal()  # noqa: N815

    def __init__(self, mirror: bool = False) -> None:
        super().__init__()
        self.setObjectName("curveEditor")
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMinimumSize(240, 240)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(
            "Drag an anchor (square) or a handle (round). Ctrl+click or drag a box to select "
            "several. Double-click the curve to add an anchor; Delete removes the selected. "
            "Right-click an anchor (kind, delete) or the curve (add an anchor, span shape)."
        )
        self.path: BezierPath | None = None
        self.selected: list[int] = []
        #: Draw the mirror image across the vertical axis (a revolved profile).
        self.mirror = mirror
        self.soft_radius = 0.0
        self.falloff: Falloff = "smooth"
        self.comb = False
        #: The host's rules, applied to every edited path (e.g. an end on the axis).
        self.constrain: Constrain | None = None
        #: Points (m) a dragged single anchor snaps onto.
        self.snap_points: list[tuple[float, float]] = []
        self._preview: BezierPath | None = None
        self._drag: str | None = None  # "anchors", "handle" or "box"
        self._drag_base: BezierPath | None = None
        self._drag_handle: tuple[int, Literal["in", "out"]] = (0, "out")
        self._drag_keep: list[int] = []
        self._press = QPointF()
        self._items: list[QGraphicsItem] = []
        scene = self.scene()
        pen = QPen(QColor(CURVE_COLOR), 2.0)
        pen.setCosmetic(True)
        self._curve = scene.addPath(QPainterPath(), pen)
        mirror_pen = QPen(QColor("#9aa5b1"), 0, Qt.PenStyle.DashLine)
        self._mirror = scene.addPath(QPainterPath(), mirror_pen)
        comb = QPen(QColor(COMB_COLOR), 0)
        self._comb = scene.addPath(QPainterPath(), comb)
        box = QPen(QColor(SELECTED_COLOR), 0, Qt.PenStyle.DashLine)
        self._box = scene.addRect(QRectF(), box)
        self._box.setVisible(False)
        self.setup_zoom(self.fit, "Show the whole curve again (or press F)")

    # -- data --------------------------------------------------------------------------
    def set_path(self, path: BezierPath | None, fit: bool = False) -> None:
        """Show ``path`` (m), keeping the selection that still exists."""
        self.path = path
        self._preview = None
        n = 0 if path is None else len(path.anchors)
        self.selected = [i for i in self.selected if i < n]
        self._draw()
        if fit and not self.zoomed:
            self.fit()

    def shown(self) -> BezierPath | None:
        """The path drawn: the drag preview, else the path."""
        return self._preview if self._preview is not None else self.path

    def select(self, indices: Sequence[int]) -> None:
        """Select these anchors."""
        n = 0 if self.path is None else len(self.path.anchors)
        self.selected = sorted({int(i) for i in indices if 0 <= i < n})
        self._draw()
        self.selectionChanged.emit()

    def _constrained(self, path: BezierPath) -> BezierPath:
        return self.constrain(path) if self.constrain is not None else path

    def commit(self, path: BezierPath) -> None:
        """Hand an edited path to the host (constrained), and show it."""
        new = self._constrained(path)
        self.path, self._preview = new, None
        self._draw()
        self.curveChanged.emit(new)

    # -- edits (also used by the tool bar and tests) ---------------------------------
    def moved_anchors(self, dx: float, dy: float) -> BezierPath:
        """The path with the selection moved by ``(dx, dy)`` (m), soft neighbours too."""
        assert self.path is not None and self.selected
        return self._constrained(
            move_anchors(self.path, self.selected, dx, dy, self.soft_radius, self.falloff)
        )

    def delete_selected(self) -> bool:
        """Remove the selected anchors (those a curve can lose); True when any went."""
        if self.path is None or not self.selected:
            return False
        path = self.path
        gone = False
        for i in sorted(self.selected, reverse=True):
            try:
                path = delete_anchor(path, i)
                gone = True
            except ValueError:
                break
        self.selected = []
        if gone:
            self.commit(path)
        return gone

    def insert(self, x: float, y: float) -> int | None:
        """Insert an anchor where the curve passes nearest ``(x, y)`` (m); its index."""
        if self.path is None:
            return None
        path, k = insert_at(self.path, (x, y))
        self.selected = [k]
        self.commit(path)
        return k

    def add_anchor(self) -> int | None:
        """Insert an anchor in the middle of the span after the selected anchor (the span
        before the last anchor of an open curve), or of the longest span when none is
        selected; the curve does not change. Returns the new anchor's index."""
        if self.path is None:
            return None
        path = self.path
        if self.selected:
            k = max(self.selected)
            if k >= path.spans:
                k = path.spans - 1
        else:
            t = np.linspace(0.0, 1.0, 33)
            lengths = [
                float(np.linalg.norm(np.diff(path.evaluate(i, t), axis=0), axis=1).sum())
                for i in range(path.spans)
            ]
            k = int(np.argmax(lengths))
        new = split_span(path, k, 0.5)
        self.selected = [k + 1]
        self.commit(new)
        return k + 1

    def set_selected_kind(self, kind: NodeKind) -> None:
        """Make the selected anchors smooth, symmetric or corners."""
        if self.path is None or not self.selected:
            return
        path = self.path
        for i in self.selected:
            path = set_kind(path, i, kind)
        self.commit(path)

    def selected_spans(self) -> list[int]:
        """Spans between consecutive selected anchors (or the span after a single one)."""
        if self.path is None or not self.selected:
            return []
        n = len(self.path.anchors)
        sel = set(self.selected)
        spans = [k for k in range(self.path.spans) if k in sel and (k + 1) % n in sel]
        if not spans and len(self.selected) == 1:
            k = self.selected[0]
            spans = [k] if k < self.path.spans else ([k - 1] if k > 0 else [])
        return spans

    def shape_spans(self, straight: bool) -> None:
        """Make the selected spans straight, or curved."""
        if self.path is None:
            return
        path = self.path
        for k in self.selected_spans():
            path = straighten_span(path, k) if straight else curve_span(path, k)
        self.commit(path)

    def scale_rotate(self, sx: float, sy: float, degrees: float) -> None:
        """Scale (factors across and up) and rotate (deg) the selection, or the whole
        curve, about its middle."""
        if self.path is None:
            return
        sel = self.selected or None
        pts = self.path.points[self.selected] if self.selected else self.path.points
        pivot = (float(pts[:, 0].mean()), float(pts[:, 1].mean()))
        m = rotation_matrix(degrees) @ scale_matrix(sx, sy)
        self.commit(transform(self.path, m, pivot, sel, self.soft_radius, self.falloff))

    def simplify(self, tolerance: float) -> int:
        """Fit the curve again with as few anchors as ``tolerance`` (m) allows (corners
        kept); the number of anchors removed."""
        if self.path is None:
            return 0
        corners = [i for i, a in enumerate(self.path.anchors) if a.kind == "corner"]
        pts, params = self.path.sample_params()
        keep = [int(np.argmin(np.abs(params - i))) for i in corners]
        new = fit_polyline(pts, tolerance, self.path.closed, keep=keep)
        if len(new.anchors) >= len(self.path.anchors):
            return 0
        removed = len(self.path.anchors) - len(new.anchors)
        self.selected = []
        self.commit(new)
        return removed

    # -- drawing -----------------------------------------------------------------------
    def _draw(self) -> None:
        for item in self._items:
            self.scene().removeItem(item)
        self._items = []
        path = self.shown()
        if path is None:
            self._curve.setPath(QPainterPath())
            self._mirror.setPath(QPainterPath())
            self._comb.setPath(QPainterPath())
            return
        pts = path.sample()
        if path.closed:
            pts = np.vstack([pts, pts[:1]])
        right, left = QPainterPath(), QPainterPath()
        for k, (x, y) in enumerate(pts):
            (right.lineTo if k else right.moveTo)(QPointF(x, -y))
            (left.lineTo if k else left.moveTo)(QPointF(-x, -y))
        self._curve.setPath(right)
        self._mirror.setPath(left if self.mirror else QPainterPath())
        self._comb.setPath(self._comb_path(path) if self.comb else QPainterPath())
        shown = set(self.selected)
        n = len(path.anchors)
        for i in self.selected:  # handles of the selected and their neighbours
            shown |= {(i - 1) % n, (i + 1) % n} if path.closed else {i - 1, i + 1}
        for i, a in enumerate(path.anchors):
            if i in shown and 0 <= i < n:
                for side, h in (("in", a.handle_in), ("out", a.handle_out)):
                    if not any(h) or (not path.closed and side == ("in" if i == 0 else "x")):
                        continue
                    hx, hy = a.point[0] + h[0], a.point[1] + h[1]
                    line = self.scene().addLine(
                        a.point[0], -a.point[1], hx, -hy, QPen(QColor(HANDLE_COLOR), 0)
                    )
                    self._items.append(line)
                    dot = QGraphicsEllipseItem(
                        -HANDLE_SIZE / 2, -HANDLE_SIZE / 2, HANDLE_SIZE, HANDLE_SIZE
                    )
                    dot.setBrush(QBrush(QColor("white")))
                    dot.setPen(QPen(QColor(HANDLE_COLOR), 1.2))
                    dot.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                    dot.setPos(QPointF(hx, -hy))
                    dot.setZValue(11)
                    dot.setToolTip(f"handle {side} of anchor {i + 1}")
                    self.scene().addItem(dot)
                    self._items.append(dot)
            box = QGraphicsRectItem(-ANCHOR_SIZE / 2, -ANCHOR_SIZE / 2, ANCHOR_SIZE, ANCHOR_SIZE)
            colour = SELECTED_COLOR if i in self.selected else CURVE_COLOR
            box.setBrush(QBrush(QColor(colour)))
            box.setPen(QPen(QColor("white"), 1.2))
            if a.kind == "corner":
                box.setRotation(45.0)  # a corner shows as a diamond
            box.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            box.setPos(QPointF(a.point[0], -a.point[1]))
            box.setZValue(12)
            box.setToolTip(f"anchor {i + 1} ({a.kind}): {a.point[0]:.3f}, {a.point[1]:.3f} m")
            self.scene().addItem(box)
            self._items.append(box)

    def _comb_path(self, path: BezierPath) -> QPainterPath:
        """Curvature spikes normal to the curve (longest a tenth of the drawing)."""
        pts, kappa = path.sample(32), path.curvature(32)
        if len(pts) < 3 or not np.any(kappa):
            return QPainterPath()
        span = float(np.ptp(pts, axis=0).max()) or 1.0
        scale = 0.1 * span / float(np.abs(kappa).max())
        d = np.gradient(pts, axis=0)
        norm = np.hypot(d[:, 0], d[:, 1])
        normal = np.column_stack([-d[:, 1], d[:, 0]]) / np.maximum(norm, 1e-12)[:, None]
        tips = pts - normal * (kappa * scale)[:, None]
        out = QPainterPath()
        for (x, y), (tx, ty) in zip(pts, tips, strict=True):
            out.moveTo(x, -y)
            out.lineTo(tx, -ty)
        return out

    def fit(self) -> None:
        """Zoom to the curve (and its mirror)."""
        path = self.shown()
        if path is None:
            return
        pts = path.sample(16)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        if self.mirror:
            lo[0] = min(float(lo[0]), -float(hi[0]))
        span = max(float(np.ptp([lo, hi], axis=0).max()), 1e-3)
        rect = QRectF(
            float(lo[0]) - 0.1 * span,
            -float(hi[1]) - 0.1 * span,
            float(hi[0] - lo[0]) + 0.2 * span,
            float(hi[1] - lo[1]) + 0.2 * span,
        )
        self.scene().setSceneRect(rect)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.fitted()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.keep_view_on_resize()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        self.zoom_event(event)

    # -- picking -----------------------------------------------------------------------
    def _metres(self, at: QPointF) -> tuple[float, float]:
        p = self.mapToScene(at.toPoint())
        return float(p.x()), float(-p.y())

    def _px(self, x: float, y: float) -> QPointF:
        return QPointF(self.mapFromScene(QPointF(x, -y)))

    def anchor_at(self, at: QPointF) -> int | None:
        """The anchor under the view point ``at`` (px), if any."""
        path = self.shown()
        if path is None:
            return None
        best, gap = None, PICK
        for i, a in enumerate(path.anchors):
            p = self._px(*a.point)
            d = math.hypot(p.x() - at.x(), p.y() - at.y())
            if d <= gap:
                best, gap = i, d
        return best

    def handle_at(self, at: QPointF) -> tuple[int, Literal["in", "out"]] | None:
        """The shown handle under ``at`` (px), if any."""
        path = self.shown()
        if path is None or not self.selected:
            return None
        n = len(path.anchors)
        near = set(self.selected)
        for i in self.selected:
            near |= {(i - 1) % n, (i + 1) % n}
        best: tuple[int, Literal["in", "out"]] | None = None
        gap = PICK
        for i in sorted(near):
            a = path.anchors[i]
            sides: tuple[tuple[Literal["in", "out"], tuple[float, float]], ...] = (
                ("in", a.handle_in),
                ("out", a.handle_out),
            )
            for side, h in sides:
                if not any(h):
                    continue
                p = self._px(a.point[0] + h[0], a.point[1] + h[1])
                d = math.hypot(p.x() - at.x(), p.y() - at.y())
                if d <= gap:
                    best, gap = (i, side), d
        return best

    def on_curve(self, at: QPointF) -> tuple[float, float] | None:
        """The curve point under ``at`` (px), m, if the curve passes within reach."""
        if self.path is None:
            return None
        x, y = self._metres(at)
        k, t, _d = self.path.nearest((x, y))
        q = self.path.evaluate(k, [t])[0]
        p = self._px(float(q[0]), float(q[1]))
        if math.hypot(p.x() - at.x(), p.y() - at.y()) <= PICK:
            return float(q[0]), float(q[1])
        return None

    # -- mouse -------------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.pan_press(event):
            return
        if self.path is None:
            return
        at = event.position()
        self._press = at
        if event.button() == Qt.MouseButton.RightButton:
            self._context(event)
            return
        handle = self.handle_at(at)
        if handle is not None:
            self._drag, self._drag_base, self._drag_handle = "handle", self.path, handle
            return
        k = self.anchor_at(at)
        mods = event.modifiers()
        add = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
        if k is not None:
            if add:
                self.select(sorted(set(self.selected) ^ {k}))
            elif k not in self.selected:
                self.select([k])
            if self.selected:
                self._drag, self._drag_base = "anchors", self.path
            return
        if not add:
            self.select([])
        self._drag, self._drag_keep = "box", self.selected[:]
        self._box.setRect(QRectF())
        self._box.setVisible(True)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.pan_move(event):
            return
        if self._drag is None or self.path is None:
            return
        kind, base = self._drag, self._drag_base
        at = event.position()
        x0, y0 = self._metres(self._press)
        x1, y1 = self._metres(at)
        if kind == "anchors" and base is not None:
            dx, dy = x1 - x0, y1 - y0
            if len(self.selected) == 1:
                i = self.selected[0]
                ax, ay = base.anchors[i].point
                tx, ty = ax + dx, ay + dy
                for sx, sy in self.snap_points:  # onto a snap point within reach
                    p, q = self._px(sx, sy), self._px(tx, ty)
                    if math.hypot(p.x() - q.x(), p.y() - q.y()) <= SNAP_PIXELS:
                        dx, dy = sx - ax, sy - ay
                        break
            self._preview = self._constrained(
                move_anchors(base, self.selected, dx, dy, self.soft_radius, self.falloff)
            )
        elif kind == "handle" and base is not None:
            i, side = self._drag_handle
            a = base.anchors[i]
            self._preview = self._constrained(
                move_handle(base, i, side, (x1 - a.point[0], y1 - a.point[1]))
            )
        elif kind == "box":
            p0, p1 = self.mapToScene(self._press.toPoint()), self.mapToScene(at.toPoint())
            self._box.setRect(QRectF(p0, p1).normalized())
            return
        self._draw()
        if self._preview is not None:
            self.curveDragging.emit(self._preview)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.pan_release(event):
            return
        kind, self._drag = self._drag, None
        if kind is None:
            return
        if kind == "box":
            self._box.setVisible(False)
            rect = self._box.rect()
            path = self.path
            if path is not None and rect.width() > 0 and rect.height() > 0:
                inside = [
                    i
                    for i, a in enumerate(path.anchors)
                    if rect.contains(QPointF(a.point[0], -a.point[1]))
                ]
                self.select(sorted(set(self._drag_keep) | set(inside)))
            return
        preview, self._preview = self._preview, None
        if preview is not None and preview != self.path:
            self.commit(preview)
        else:
            self._draw()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        q = self.on_curve(event.position())
        if q is not None and self.anchor_at(event.position()) is None:
            self.insert(*q)
        elif q is None and self.anchor_at(event.position()) is None:
            self.fit_view()  # a double click on empty space shows it all again

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
            return
        if not self.zoom_key(event):
            super().keyPressEvent(event)

    def _context(self, event: QMouseEvent) -> None:
        """Right-click: the menu of the anchor or the curve under the pointer."""
        menu = self.context_menu(event.position())
        if menu is not None:
            menu.popup(event.globalPosition().toPoint())

    def context_menu(self, at: QPointF) -> QMenu | None:
        """The right-click menu at ``at`` (px): an anchor's kind and Delete, or Add anchor
        here and the span's shape on the curve (None: nothing under the pointer)."""
        assert self.path is not None
        menu = QMenu(self)
        k = self.anchor_at(at)
        if k is not None:
            if k not in self.selected:
                self.select([k])
            for kind in NODE_KINDS:
                action = menu.addAction(f"Make {kind}")
                action.triggered.connect(lambda _c=False, kd=kind: self.set_selected_kind(kd))
            menu.addSeparator()
            n = len(self.selected)
            remove = menu.addAction("Delete anchor" if n == 1 else f"Delete {n} anchors")
            remove.triggered.connect(lambda _c=False: self.delete_selected())
        else:
            q = self.on_curve(at)
            if q is None:
                return None
            add = menu.addAction("Add anchor here")
            add.triggered.connect(lambda _c=False, x=q[0], y=q[1]: self.insert(x, y))
            menu.addSeparator()
            span, _t, _d = self.path.nearest(q)
            for label, straight in (("Make span straight", True), ("Make span curved", False)):
                action = menu.addAction(label)
                action.triggered.connect(
                    lambda _c=False, s=straight, sp=span: self._shape_span(sp, s)
                )
        return menu

    def _shape_span(self, k: int, straight: bool) -> None:
        if self.path is not None:
            self.commit(straighten_span(self.path, k) if straight else curve_span(self.path, k))


class CurveTools(QWidget):
    """Tool bar of a :class:`CurveEditor`: soft radius and falloff, the selected anchors'
    kind, straight or curved spans, simplify within a tolerance, scale and rotate, and
    the curvature comb."""

    def __init__(self, editor: CurveEditor) -> None:
        super().__init__()
        self.editor = editor
        self.setObjectName("curveTools")
        self.soft = QDoubleSpinBox()
        self.soft.setObjectName("curveSoftRadius")
        self.soft.setRange(0.0, 50.0)
        self.soft.setDecimals(2)
        self.soft.setSingleStep(0.05)
        self.soft.setSuffix(" m")
        self.soft.setSpecialValueText("off")
        self.soft.setToolTip("Anchors within this distance along the curve follow a drag")
        self.soft.valueChanged.connect(lambda v: setattr(editor, "soft_radius", float(v)))
        self.falloff = QComboBox()
        self.falloff.setObjectName("curveFalloff")
        self.falloff.addItems(list(FALLOFFS))
        self.falloff.currentTextChanged.connect(lambda t: setattr(editor, "falloff", t))
        self.kind = QComboBox()
        self.kind.setObjectName("curveAnchorKind")
        self.kind.addItems(["Anchor kind…", *NODE_KINDS])
        self.kind.setToolTip("Make the selected anchors smooth, symmetric or corners")
        self.kind.activated.connect(self._kind_chosen)
        add = QPushButton("Add anchor")
        add.setObjectName("curveAddAnchor")
        add.setToolTip(
            "Add an anchor in the middle of the span after the selected anchor (or of the "
            "longest span); the curve keeps its shape. Or double-click the curve where you "
            "want one."
        )
        add.clicked.connect(lambda: editor.add_anchor())
        remove = QPushButton("Delete anchor")
        remove.setObjectName("curveDeleteAnchor")
        remove.setToolTip(
            "Delete the selected anchors (or press Delete); the spans either side become one, "
            "fitted to the curve they replace"
        )
        remove.clicked.connect(lambda: editor.delete_selected())
        straight = QPushButton("Straight span")
        straight.setObjectName("curveStraight")
        straight.setToolTip("Make the span(s) between the selected anchors a straight line")
        straight.clicked.connect(lambda: editor.shape_spans(True))
        curved = QPushButton("Curved span")
        curved.setObjectName("curveCurved")
        curved.setToolTip("Give the span(s) between the selected anchors handles to drag")
        curved.clicked.connect(lambda: editor.shape_spans(False))
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setObjectName("curveTolerance")
        self.tolerance.setRange(0.1, 100.0)
        self.tolerance.setDecimals(1)
        self.tolerance.setValue(1.0)
        self.tolerance.setSuffix(" mm")
        simplify = QPushButton("Simplify")
        simplify.setObjectName("curveSimplify")
        simplify.setToolTip("Fit the curve again with as few anchors as the tolerance allows")
        simplify.clicked.connect(self._simplify)
        self.sx = self._percent("curveScaleAcross", "Scale across")
        self.sy = self._percent("curveScaleUp", "Scale up")
        self.angle = QDoubleSpinBox()
        self.angle.setObjectName("curveRotate")
        self.angle.setRange(-180.0, 180.0)
        self.angle.setDecimals(1)
        self.angle.setSuffix(" °")
        apply = QPushButton("Apply")
        apply.setObjectName("curveApplyTransform")
        apply.setToolTip("Scale and rotate the selected anchors (or the whole curve)")
        apply.clicked.connect(self._transform)
        self.comb = QCheckBox("Curvature comb")
        self.comb.setObjectName("curveComb")
        self.comb.toggled.connect(self._comb)
        self.status = QLabel("")
        self.status.setObjectName("curveStatus")
        rows: list[list[QWidget]] = [
            [QLabel("Soft radius"), self.soft, self.falloff, add, remove],
            [self.kind, straight, curved],
            [QLabel("Simplify within"), self.tolerance, simplify, self.comb],
            [QLabel("Scale"), self.sx, QLabel("×"), self.sy, QLabel("Rotate"), self.angle, apply],
        ]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widgets in rows:
            row = QHBoxLayout()
            for w in widgets:
                row.addWidget(w)
            row.addStretch(1)
            layout.addLayout(row)
        layout.addWidget(self.status)

    @staticmethod
    def _percent(name: str, tip: str) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setObjectName(name)
        box.setRange(1.0, 1000.0)
        box.setDecimals(1)
        box.setValue(100.0)
        box.setSuffix(" %")
        box.setToolTip(tip)
        return box

    def _kind_chosen(self, index: int) -> None:
        if index > 0:
            self.editor.set_selected_kind(NODE_KINDS[index - 1])
        self.kind.setCurrentIndex(0)

    def _simplify(self) -> None:
        before = self.editor.path
        removed = self.editor.simplify(self.tolerance.value() / 1000.0)
        after = self.editor.path
        if removed and before is not None and after is not None:
            dev = deviation(after, before.sample()) * 1000.0
            self.status.setText(
                f"{removed} anchors removed; {len(after.anchors)} left, within {dev:.1f} mm"
            )
        else:
            self.status.setText("Already as simple as the tolerance allows.")

    def _transform(self) -> None:
        self.editor.scale_rotate(
            self.sx.value() / 100.0, self.sy.value() / 100.0, self.angle.value()
        )
        for box, value in ((self.sx, 100.0), (self.sy, 100.0), (self.angle, 0.0)):
            box.setValue(value)

    def _comb(self, on: bool) -> None:
        self.editor.comb = on
        self.editor._draw()
