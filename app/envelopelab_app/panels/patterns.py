"""2D pattern editor: flat panel rows with allowances, labels, grain, zones, tapes, features.

The pieces are stacked vertically in the order they are sewn up a gore: the scoop (if
any) at the bottom, the panel rows from the mouth up, and the parachute on top. Each piece
is drawn in its own panel coordinates (x across, y up from its finished bottom seam, m)
inside a container item placed at its slot of the stack.

Only the base envelope is drawn here. The envelope panels a special shape is sewn on (its
footprint line, match marks and feed holes) are shown with that shape, in the Special
shapes window (*Envelope panels*, :mod:`envelopelab_app.marking_view`).

Rows are drawn from the *last generated* patterns. When the design changed since then the
view says so (a STALE banner, greyed rows) until the patterns are regenerated: it never
shows outdated patterns as current. Dragging outline handles in *Edit outline* mode makes a
flagged manual override (recorded in the provenance log).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QResizeEvent,
    QTransform,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSplitter,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from envelopelab.curves.spec import CurveSpec
from envelopelab.export.templates import roll_fit, turn_points
from envelopelab.geometry.gore import PanelRow, half_panel
from envelopelab.project.deviation import PanelDeviation
from envelopelab.project.gore_design import (
    default_allowance,
    editable_outline,
    half_gore_rows,
    row_allowance,
    row_zone,
)
from envelopelab.project.model import RowPattern
from envelopelab.rigging.parachute import CentrePanel
from envelopelab_app.controller import WorkspaceController
from envelopelab_app.curve_editor import CurveEditor, CurveTools
from envelopelab_app.display_geometry import thin
from envelopelab_app.hints import set_hint
from envelopelab_app.pattern_layout import shelf_layout
from envelopelab_app.placement_view import EnvelopeInlay
from envelopelab_app.refresh import Refresher
from envelopelab_app.result_view import diverging_rgb
from envelopelab_app.theme import StatusBanner

GAP = 0.4  # m between rows in the layout
ZONE_FALLBACK = "#d9e7f5"


def _polygon(points: np.ndarray, dx: float, exact: bool = False) -> QPolygonF:
    """Panel points (m, y up) as a scene polygon (y down) shifted by ``dx`` (m), thinned
    for drawing (:func:`~envelopelab_app.display_geometry.thin`) unless ``exact``."""
    pts = np.asarray(points, dtype=np.float64) if exact else thin(points)
    return QPolygonF([QPointF(float(x) + dx, -float(y)) for x, y in pts])


def _box(points: np.ndarray, dx: float) -> QRectF:
    """Scene bounding box of panel points (m, y up) shifted by ``dx`` (m)."""
    pts = np.asarray(points, dtype=np.float64)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    return QRectF(float(lo[0]) + dx, -float(hi[1]), float(hi[0] - lo[0]), float(hi[1] - lo[1]))


class OutlineHandle(QGraphicsEllipseItem):
    """Draggable vertex of an outline being edited (scene units m)."""

    def __init__(self, view: PatternView, index: int, pos: QPointF) -> None:
        super().__init__(-5, -5, 10, 10)
        self.view = view
        self.index = index
        self.setPos(pos)
        self.setBrush(QBrush(QColor("#d62728")))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setZValue(20)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:  # noqa: N802
        super().mouseReleaseEvent(event)
        QTimer.singleShot(0, self.view.commit_outline)


class FeatureMarker(QGraphicsEllipseItem):
    """A feature location; dragging it moves the feature (one undoable edit)."""

    def __init__(self, view: PatternView, letter: str, index: int, radius: float) -> None:
        super().__init__(-radius, -radius, 2 * radius, 2 * radius)
        self.view = view
        self.letter = letter
        self.index = index
        self.setPen(QPen(QColor("#9467bd"), 0))
        self.setBrush(QBrush(QColor(148, 103, 189, 60)))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setZValue(15)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:  # noqa: N802
        super().mouseReleaseEvent(event)
        QTimer.singleShot(0, lambda: self.view.commit_feature(self))


#: Print-roll layout: page margin (as the 1:1 PDF, m), roll fill and edge colours, and the
#: colour of a piece larger than the roll.
ROLL_MARGIN = 0.02
ROLL_FILL = "#f4f7fb"
ROLL_EDGE = "#1565c0"
OVERSIZE_TEXT = "#8a6d3b"


@dataclass(frozen=True)
class _Piece:
    """A piece to draw: its cut outline (local, m), its height in the assembled stack
    (m), how to draw it at a scene origin, and its name (for the print-roll note)."""

    outline: np.ndarray
    stacked_y: float
    draw: Callable[[QPointF], None]
    name: str = ""


class PatternView(QGraphicsView):
    """The drawing (see module docstring)."""

    def __init__(self, panel: PatternPanel) -> None:
        super().__init__()
        self.panel = panel
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.offsets: dict[str, QPointF] = {}
        self.handles: list[OutlineHandle] = []
        self.edit_letter: str | None = None
        self.content_rect = QRectF()
        self._relayout = QTimer(self)
        self._relayout.setSingleShot(True)
        self._relayout.setInterval(150)
        self._relayout.timeout.connect(self.panel.relayout_for_view)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        # Re-pack once the resizing settles (a drag sends many events).
        self._relayout.start()

    def wheelEvent(self, event: object) -> None:  # noqa: N802
        delta = event.angleDelta().y()  # type: ignore[attr-defined]
        factor = 1.15 if delta > 0 else 1 / 1.15
        self.scale(factor, factor)

    def mousePressEvent(self, event: object) -> None:  # noqa: N802
        point: QPoint = event.position().toPoint()  # type: ignore[attr-defined]
        pos = self.mapToScene(point)
        for letter, origin in self.offsets.items():
            rows = self.panel.rows_by_letter()
            row = rows.get(letter)
            if row is None:
                continue
            outline = _polygon(row.cut_outline, 0.0)
            if outline.containsPoint(pos - origin, Qt.FillRule.OddEvenFill):
                self.panel.controller.select(f"row:{letter}")
                break
        super().mousePressEvent(event)  # type: ignore[arg-type]

    def commit_outline(self) -> None:
        """Turn the handle positions into a manual outline override."""
        if self.edit_letter is None or not self.handles:
            return
        # Handles are children of the row's container: their positions are panel coordinates.
        points = [(float(h.pos().x()), float(-h.pos().y())) for h in self.handles]
        self.panel.controller.edit("set_manual_outline", self.edit_letter, points)

    def commit_feature(self, marker: FeatureMarker) -> None:
        """Move a feature location to where its marker was dropped."""
        session = self.panel.controller.session
        if session is None:
            return
        row = session.patterns.row(marker.letter)
        if marker.index >= len(row.feature_locations):
            return
        centre = marker.mapToParent(marker.rect().center())
        features = [f.model_dump() for f in row.feature_locations]
        features[marker.index]["x"] = float(centre.x())
        features[marker.index]["y"] = float(-centre.y())
        self.panel.controller.set_row_pattern(
            marker.letter, {"feature_locations": features}, f"Row {marker.letter}: move feature"
        )


#: Tessellation of the deviation overlay (its colours: result_view.diverging_rgb).
HEAT_PER_GORE = 6
HEAT_PER_ROW = 8
#: Text of the banner's action.
REGENERATE = "Regenerate patterns"


class PatternPanel(QWidget):
    """2D pattern editor panel."""

    def __init__(self, controller: WorkspaceController, gpu: bool = False) -> None:
        super().__init__()
        self.controller = controller
        self._updating = False
        self.banner = StatusBanner()
        self.banner.setObjectName("statusBanner")
        self.banner.actionTriggered.connect(self.regenerate)
        self.view = PatternView(self)
        toolbar = QToolBar()
        toolbar.setObjectName("panelToolbar")
        self.regenerate_action = toolbar.addAction("Regenerate patterns")
        self.regenerate_action.triggered.connect(self.regenerate)
        fit = toolbar.addAction("Fit view")
        fit.triggered.connect(self.fit)
        self.layout_mode = QComboBox()
        self.layout_mode.setObjectName("patternLayout")
        self.layout_mode.addItem("Side by side", "shelves")
        self.layout_mode.addItem("Assembled gore", "assembled")
        self.layout_mode.addItem("On the print roll", "roll")
        self.layout_mode.setToolTip(
            "Side by side: the pieces in order on shelves that fill the view. Assembled "
            "gore: the rows stacked as they are sewn, the parachute on top. On the print "
            "roll: every piece as its 1:1 page is printed, the page width across the roll "
            "(Preferences ▸ Print roll width) and the roll running down. Display only; the "
            "cut files are not affected."
        )
        self.layout_mode.activated.connect(self._layout_changed)
        self._layout_aspect = 1.6
        toolbar.addWidget(QLabel(" Layout: "))
        toolbar.addWidget(self.layout_mode)
        self.edit_outline = QCheckBox("Edit outline (manual override)")
        self.edit_outline.toggled.connect(self._toggle_edit)
        toolbar.addWidget(self.edit_outline)
        toolbar.addWidget(QLabel(" Overlay: "))
        self.overlay = QComboBox()
        self.overlay.setObjectName("patternOverlay")
        self.overlay.addItem("None", None)
        self.overlay.addItem("Deviation from design", "deviation")
        self.overlay.setToolTip(
            "Colour the panels by how far the solved envelope lies outside (red) or inside "
            "(blue) the design there: of the gores cut from a row, the one that deviates "
            "most at each point. Needs a current, converged run."
        )
        self.overlay.activated.connect(lambda _i: self.refresh())
        toolbar.addWidget(self.overlay)
        #: Deviation per row (and what it was made for), for the overlay.
        self._heat: tuple[tuple[object, ...], dict[str, PanelDeviation], str] | None = None
        self._heat_limit = 1e-3  # m

        form_box = QGroupBox("Selected row")
        self.form_box = form_box
        form = QFormLayout(form_box)
        self.row_label = QLabel("-")
        self.label_text = QLineEdit()
        self.label_text.setPlaceholderText("PANEL <row> x<N>")
        self.label_text.editingFinished.connect(self._label_edited)
        self.grain = QDoubleSpinBox()
        self.grain.setRange(-180.0, 180.0)
        self.grain.setSuffix(" °")
        self.grain.setDecimals(1)
        self.grain.editingFinished.connect(self._grain_edited)
        self.zone = QComboBox()
        self.zone.activated.connect(self._zone_edited)
        self.default_allowance = QDoubleSpinBox()
        self.default_allowance.setRange(0.0, 200.0)
        self.default_allowance.setSuffix(" mm")
        self.default_allowance.setDecimals(1)
        self.default_allowance.editingFinished.connect(self._default_allowance_edited)
        self.row_allowance = QDoubleSpinBox()
        self.row_allowance.setRange(-1.0, 200.0)
        self.row_allowance.setSpecialValueText("design default")
        self.row_allowance.setSuffix(" mm")
        self.row_allowance.setDecimals(1)
        self.row_allowance.editingFinished.connect(self._row_allowance_edited)
        self.roll_label = QLabel("-")
        self.roll_label.setObjectName("rowOnRoll")
        self.roll_label.setWordWrap(True)
        self.roll_label.setToolTip(
            "How this panel's 1:1 page goes on the print roll (Preferences ▸ Print roll "
            "width): the page width runs across the roll"
        )
        form.addRow("Row", self.row_label)
        form.addRow("Page on print roll", self.roll_label)
        self.half_gore = QCheckBox("Cut as two half gores (sewn down the centre)")
        self.half_gore.setObjectName("rowHalfGore")
        self.half_gore.setToolTip(
            "Cut each panel of this row as a left and a right half, sewn together along "
            "the gore centreline: about half as wide on the print roll. The sewn envelope "
            "is the same; the build pack gets both halves and the centre seam."
        )
        self.half_gore.toggled.connect(self._half_gore_toggled)
        form.addRow("Half gores", self.half_gore)
        form.addRow("Label", self.label_text)
        form.addRow("Grain direction", self.grain)
        form.addRow("Fabric zone", self.zone)
        form.addRow("Seam allowance (all rows)", self.default_allowance)
        form.addRow("Seam allowance (this row)", self.row_allowance)

        self.notch_edge = QComboBox()
        self.notch_edge.addItems(["left", "right", "bottom", "top"])
        self.notch_pos = QDoubleSpinBox()
        self.notch_pos.setRange(0.0, 1.0)
        self.notch_pos.setSingleStep(0.05)
        self.notch_pos.setValue(0.5)
        add_notch = QPushButton("Add notch")
        add_notch.clicked.connect(self._add_notch)
        notch_row = QHBoxLayout()
        for w in (self.notch_edge, self.notch_pos, add_notch):
            notch_row.addWidget(w)
        form.addRow("Notch (edge, fraction)", notch_row)

        self.tape_y = QDoubleSpinBox()
        self.tape_y.setRange(0.0, 100.0)
        self.tape_y.setSuffix(" m")
        self.tape_y.setDecimals(3)
        add_tape = QPushButton("Add tape across")
        add_tape.clicked.connect(self._add_tape)
        tape_row = QHBoxLayout()
        tape_row.addWidget(self.tape_y)
        tape_row.addWidget(add_tape)
        form.addRow("Tape path at height", tape_row)

        self.feature = QComboBox()
        self.feature_r = QDoubleSpinBox()
        self.feature_r.setRange(0.01, 10.0)
        self.feature_r.setValue(0.2)
        self.feature_r.setSuffix(" m")
        add_feature = QPushButton("Place feature")
        add_feature.clicked.connect(self._add_feature)
        feature_row = QHBoxLayout()
        for w in (self.feature, self.feature_r, add_feature):
            feature_row.addWidget(w)
        form.addRow("Feature (radius)", feature_row)

        self.marks = QListWidget()
        self.marks.setObjectName("rowMarks")
        self.marks.setMaximumHeight(110)
        remove_mark = QPushButton("Remove selected mark")
        remove_mark.clicked.connect(self._remove_mark)
        form.addRow("Marks on this row", self.marks)
        form.addRow(remove_mark)
        clear_ann = QPushButton("Clear notches, tapes and features")
        clear_ann.clicked.connect(self._clear_annotations)
        self.clear_override = QPushButton("Remove manual override")
        self.clear_override.clicked.connect(self._clear_override)
        form.addRow(clear_ann)
        form.addRow(self.clear_override)
        # The side as anchors and handles (ADR-0081): the left side mirrors it.
        self.side_start = QPushButton("Shape the side with anchors (manual override)")
        self.side_start.setObjectName("patternSideStart")
        self.side_start.setToolTip(
            "Override this row's outline by its right side as anchors and tangent handles, "
            "starting from the outline as it is now. The left side is always its mirror "
            "image, so the gore seams keep one length; the top and bottom edges stay "
            "straight between the corners."
        )
        self.side_start.clicked.connect(self._start_side)
        form.addRow(self.side_start)
        self.side_box = QWidget()
        self.side_box.setObjectName("patternSideBox")
        side_layout = QVBoxLayout(self.side_box)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(
            QLabel("Right side, bottom corner to top corner (m); dashed: the left side")
        )
        self.side_view = CurveEditor(mirror=True)
        self.side_view.setObjectName("patternSide")
        self.side_view.setMinimumHeight(320)
        self.side_view.curveChanged.connect(self._side_edited)
        side_layout.addWidget(self.side_view, 1)
        self.side_tools = CurveTools(self.side_view)
        side_layout.addWidget(self.side_tools)
        self.side_box.setVisible(False)
        form.addRow(self.side_box)
        #: The row whose side is shown (the view is fitted when another is chosen).
        self._side_of: str | None = None

        form_holder = QWidget()
        form_holder.setObjectName("sidePanel")  # the shared theme draws its box as a card
        holder_layout = QVBoxLayout(form_holder)
        holder_layout.setContentsMargins(8, 0, 8, 8)
        holder_layout.addWidget(form_box)
        scroll = QScrollArea()
        scroll.setWidget(form_holder)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # The selected row's form beside the balloon in 3D, that row highlighted on it.
        self.inlay = EnvelopeInlay("patternsInlay", controller, gpu, self._inlay_selection)
        bottom = QSplitter(Qt.Orientation.Horizontal)
        bottom.setObjectName("patternBottomSplitter")
        bottom.setChildrenCollapsible(False)
        bottom.addWidget(scroll)
        bottom.addWidget(self.inlay)
        bottom.setStretchFactor(0, 3)
        bottom.setStretchFactor(1, 2)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setObjectName("patternPanelSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.view)
        splitter.addWidget(bottom)
        # A tall drawing for the vertical stack of pieces; the row form below it.
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([700, 250])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        layout.addWidget(self.banner)
        self.overlay_note = QLabel()
        self.overlay_note.setObjectName("overlayNote")
        self.overlay_note.setWordWrap(True)
        self.overlay_note.setContentsMargins(8, 2, 8, 2)
        self.overlay_note.hide()
        layout.addWidget(self.overlay_note)
        layout.addWidget(splitter)

        self.refresher = Refresher(
            self,
            self.refresh,
            lambda: controller.revision,
            (
                controller.stateChanged,
                controller.artifactsChanged,
                controller.sessionChanged,
                controller.selectionChanged,
                controller.shapesChanged,
            ),
            defer_hidden=lambda: controller.defer_hidden,
        )
        self.refresh()

    # -- data ---------------------------------------------------------------------------

    def rows_by_letter(self) -> dict[str, PanelRow]:
        cache = self.controller.patterns_cache
        return {} if cache is None else {r.label: r for r in cache.rows}

    def selected_letter(self) -> str | None:
        sel = self.controller.selection
        if sel.startswith("row:"):
            return sel[4:]
        design = self.controller.design
        if design is not None and design.gores is not None and design.gores.panel_rows:
            return design.gores.panel_rows[0].letter
        return None

    def _inlay_selection(self) -> str:
        """What the 3D inlay highlights: the selected row (the first row by default)."""
        letter = self.selected_letter()
        return f"row:{letter}" if letter is not None else self.controller.selection

    def regenerate(self) -> None:
        """Generate the patterns from the current design."""
        self.controller.regenerate_patterns()
        self.fit()

    def fit(self) -> None:
        """Zoom to the drawn panels."""
        rect = self.view.content_rect
        if not rect.isEmpty():
            self.view.fitInView(
                rect.adjusted(-0.2, -0.2, 0.2, 0.2), Qt.AspectRatioMode.KeepAspectRatio
            )

    # -- drawing ------------------------------------------------------------------------

    def _zone_color(self, zone: str) -> QColor:
        design = self.controller.design
        fabric_id = design.zones.get(zone) if design is not None else None
        fabric = self.controller.fabrics.fabric(fabric_id) if fabric_id else None
        color = QColor(fabric.color) if fabric is not None else QColor(ZONE_FALLBACK)
        if not color.isValid():
            color = QColor(ZONE_FALLBACK)
        color.setAlpha(90)
        return color

    def refresh(self) -> None:
        """Redraw from the last generated patterns and the current annotations."""
        self._updating = True
        try:
            self._draw()
            self._fill_form()
        finally:
            self._updating = False

    def _draw(self) -> None:
        scene = self.view.scene()
        scene.clear()
        self.view.handles = []
        self.view.offsets = {}
        self.parachute_item: QGraphicsPolygonItem | None = None
        self.centre_item: QGraphicsPolygonItem | None = None
        self.scoop_item: QGraphicsPolygonItem | None = None
        first = self.view.content_rect.isEmpty()
        self.view.content_rect = QRectF()
        session = self.controller.session
        status = self.controller.artifact_status("patterns")
        if session is None or not self.controller.is_gore:
            self.banner.set_status("info", "No standard-gore design: nothing to draw.")
            return
        if status != "current" and self.controller.patterns_error:
            # Automatic (or pressed) regeneration failed: say why, never only "stale".
            self.banner.set_status(
                "error",
                "Patterns could not be regenerated.",
                f"{self.controller.patterns_error}. Fix the design, then regenerate "
                "(the pieces shown, if any, are from before the edit).",
                REGENERATE,
            )
            if status == "not built":
                return
        elif status == "not built":
            self.banner.set_status(
                "info",
                "Patterns have not been generated yet.",
                "Regenerate them to draw the cut pieces.",
                REGENERATE,
            )
            return
        elif status == "stale":
            self.banner.set_status(
                "stale",
                "Patterns are STALE.",
                "The design changed since they were generated (shown greyed). Regenerate "
                "them before using them.",
                REGENERATE,
            )
        else:
            self.banner.set_status("ok", "Patterns are current.")
        stale = status == "stale"
        design = session.design
        assert design.gores is not None
        selected = self.selected_letter()
        pieces: list[_Piece] = []
        y = 0.0
        scoop = self.controller.rigging.scoop if self.controller.rigging is not None else None
        if scoop is not None:
            # Below the mouth row: its top edge meets the mouth row's bottom edge.
            def draw_scoop(origin: QPointF, scoop: Any = scoop) -> None:
                self.scoop_item = self._piece(
                    scoop.panel,
                    f"SCOOP x{scoop.gore_count}",
                    scoop.zone,
                    origin,
                    stale,
                    f"gores {scoop.first_gore}-{scoop.first_gore + scoop.gore_count - 1}; "
                    "top edge sewn to the mouth row, bottom edge free",
                )

            pieces.append(
                _Piece(
                    scoop.panel.cut_outline,
                    -(scoop.panel.finished_height + GAP),
                    draw_scoop,
                    "scoop",
                )
            )
        heat = self._overlay(stale)
        for row in self.rows_by_letter().values():
            ann = session.patterns.row(row.label)

            def draw_row(
                origin: QPointF,
                row: PanelRow = row,
                ann: RowPattern = ann,
            ) -> None:
                self.view.offsets[row.label] = origin
                container = self._in_container(
                    origin,
                    partial(
                        self._draw_row,
                        row,
                        ann,
                        0.0,
                        stale,
                        row.label == selected,
                        design.gores.count if design.gores is not None else 0,
                    ),
                )
                if heat is not None and row.label in heat[0]:
                    self._draw_heat(container, heat[0][row.label], heat[1])

            pieces.append(_Piece(row.cut_outline, y, draw_row, f"row {row.label}"))
            y += row.finished_height + GAP
        pieces += self._parachute_pieces(y, stale)
        if pieces:
            y = max(y, max(float(p.stacked_y + p.outline[:, 1].max()) for p in pieces) + GAP)
        if self.layout_mode.currentData() == "roll":
            self._draw_on_roll(self._half_pieces(pieces))
        else:
            for piece, origin in zip(pieces, self._origins(pieces), strict=True):
                piece.draw(origin)
                self._grow(piece.outline, origin)
                self._mark_oversize(piece, origin)
        if first:
            QTimer.singleShot(0, self.fit)

    def _mark_oversize(self, piece: _Piece, origin: QPointF) -> None:
        """Label a piece whose 1:1 page is wider than the print roll at any turn."""
        roll = self.controller.prefs.print_roll_width
        cuts = self._cut_pieces(piece)
        fit = max((roll_fit(c, roll) for _n, c, _f in cuts), key=lambda f: f.across)
        if not fit.oversize:
            return
        halves = " (each half)" if len(cuts) > 1 else ""
        flag = QGraphicsSimpleTextItem(f"▲ larger than the {roll * 1000:.0f} mm roll{halves}")
        flag.setBrush(QBrush(QColor(OVERSIZE_TEXT)))
        flag.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        top = float(piece.outline[:, 1].max())
        flag.setPos(origin + QPointF(float(piece.outline[:, 0].min()), -top))
        # Above the piece whatever the zoom: lift it by its own height, in pixels.
        flag.setTransform(QTransform.fromTranslate(0.0, -flag.boundingRect().height() - 2))
        flag.setToolTip(
            f"{piece.name}: {fit.across * 1000:.0f} mm across the roll at its narrowest "
            f"({fit.describe()}); join paper, or add a row to split it"
        )
        self.view.scene().addItem(flag)

    def _cut_pieces(self, piece: _Piece) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """What is cut for ``piece``: (name, cut outline, finished outline), m; the two
        halves of a row cut as half gores, else the piece itself."""
        session = self.controller.session
        letter = piece.name.removeprefix("row ") if piece.name.startswith("row ") else None
        if session is None or letter is None or letter not in half_gore_rows(session.design):
            return [(piece.name, piece.outline, piece.outline)]
        row = self.rows_by_letter().get(letter)
        if row is None:
            return [(piece.name, piece.outline, piece.outline)]
        allowance = row_allowance(session.design, session.patterns, letter)
        return [
            (f"{piece.name} {h.side} half", h.cut, h.finished) for h in half_panel(row, allowance)
        ]

    def _half_pieces(self, pieces: list[_Piece]) -> list[_Piece]:
        """``pieces`` with every row cut as half gores replaced by its two halves (for the
        print-roll layout: each half is a page of its own)."""
        out: list[_Piece] = []
        session = self.controller.session
        for piece in pieces:
            cuts = self._cut_pieces(piece)
            if len(cuts) == 1 or session is None:
                out.append(piece)
                continue
            zone = row_zone(session.design, session.patterns, piece.name.removeprefix("row "))
            for name, cut, finished in cuts:

                def draw(
                    origin: QPointF,
                    cut: np.ndarray = cut,
                    finished: np.ndarray = finished,
                    name: str = name,
                    zone: str = zone,
                ) -> None:
                    scene = self.view.scene()
                    edge = QGraphicsPolygonItem(_polygon(cut, origin.x()))
                    edge.setPos(0.0, origin.y())
                    pen = QPen(QColor("#333333"), 0, Qt.PenStyle.DashLine)
                    edge.setPen(pen)
                    scene.addItem(edge)
                    body = QGraphicsPolygonItem(_polygon(finished, origin.x()))
                    body.setPos(0.0, origin.y())
                    body.setBrush(QBrush(self._zone_color(zone)))
                    line = QPen(QColor("#1f3b57"), 1.5)
                    line.setCosmetic(True)
                    body.setPen(line)
                    body.setToolTip(f"{name} (half gore)")
                    scene.addItem(body)
                    label = QGraphicsSimpleTextItem(name.removeprefix("row ").upper())
                    small = label.font()
                    small.setPointSizeF(7.5)
                    label.setFont(small)
                    label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                    mid = finished.mean(axis=0)
                    label.setPos(origin.x() + float(mid[0]) - 0.2, origin.y() - float(mid[1]))
                    scene.addItem(label)

                out.append(_Piece(cut, piece.stacked_y, draw, name))
        return out

    def _draw_on_roll(self, pieces: list[_Piece]) -> None:
        """Every piece as its 1:1 page is printed (:func:`roll_fit`): turned, its page
        width across a strip of the print roll, one page after the other down the roll."""
        scene = self.view.scene()
        roll = self.controller.prefs.print_roll_width
        y = 0.0  # scene y of the next page's top, m (y grows down the roll)
        placed = []
        for piece in pieces:
            fit = roll_fit(piece.outline, roll)
            container = self._in_container(
                QPointF(0.0, 0.0), partial(piece.draw, QPointF(0.0, 0.0))
            )
            turned = turn_points(piece.outline, fit.angle)
            lo, hi = turned.min(axis=0), turned.max(axis=0)
            # Panel coordinates are drawn with y negated: turn the other way on the scene,
            # and place the turned cut outline MARGIN inside its page.
            pos = QPointF(ROLL_MARGIN - float(lo[0]), y + ROLL_MARGIN + float(hi[1]))
            container.setRotation(-fit.angle)
            container.setPos(pos)
            box = QRectF(0.0, y, fit.across, fit.along)
            placed.append((piece, fit, box))
            self.view.content_rect = self.view.content_rect.united(box)
            y += fit.along
        if not placed:
            return
        strip = QRectF(0.0, 0.0, roll, y)
        back = scene.addRect(strip, QPen(Qt.PenStyle.NoPen), QBrush(QColor(ROLL_FILL)))
        back.setZValue(-10)
        edge = QPen(QColor(ROLL_EDGE), 2)
        edge.setCosmetic(True)
        for x in (0.0, roll):
            scene.addLine(x, 0.0, x, y, edge)
        title = QGraphicsSimpleTextItem(
            f"Print roll {roll * 1000:.0f} mm wide (edges in blue), running down; each page "
            "as printed"
        )
        title.setBrush(QBrush(QColor(ROLL_EDGE)))
        title.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        title.setPos(0.0, 0.0)
        # Room for it when the view is fitted (a fraction of the roll drawn, m).
        self.view.content_rect = self.view.content_rect.united(
            QRectF(0.0, -max(0.3, 0.05 * y), roll, 0.1)
        )
        # Above the roll's top whatever the zoom: lift it by its own height, in pixels.
        title.setTransform(QTransform.fromTranslate(0.0, -title.boundingRect().height() - 4))
        scene.addItem(title)
        page = QPen(QColor("#9aa3ad"), 1, Qt.PenStyle.DotLine)
        page.setCosmetic(True)
        for piece, fit, box in placed:
            scene.addRect(box, page)
            note = QGraphicsSimpleTextItem(
                f"{piece.name}: {fit.across * 1000:.0f} mm across, {fit.describe()}"
                if fit.fits
                else f"▲ {piece.name}: LARGER THAN THE {roll * 1000:.0f} mm ROLL "
                f"({fit.across * 1000:.0f} mm at its narrowest)"
            )
            note.setBrush(QBrush(QColor("#333333" if fit.fits else OVERSIZE_TEXT)))
            note.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            note.setPos(max(box.right(), roll) + 0.05, box.top() + 0.02)
            scene.addItem(note)
            self.view.content_rect = self.view.content_rect.united(
                QRectF(box.right(), box.top(), 1.5, 0.1)
            )

    def _overlay(self, stale: bool) -> tuple[dict[str, PanelDeviation], float] | None:
        """The deviation overlay's values per row and its colour limit (m), or None (with
        the reason in the note) when it is off or cannot be shown."""
        if self.overlay.currentData() != "deviation":
            self.overlay_note.hide()
            return None
        self.overlay_note.show()
        session = self.controller.session
        record = None
        if session is not None:
            current = [
                r
                for r in session.project.runs
                if r.converged and session.run_status(r) == "current"
            ]
            # A current CalculiX run (the verification) first, else the latest preview.
            current.sort(key=lambda r: (r.solver == "calculix", r.created))
            record = current[-1] if current else None
        if stale or session is None or record is None:
            why = "the patterns are stale" if stale else "no current, converged run"
            self.overlay_note.setText(f"Deviation overlay not shown: {why}.")
            return None
        key = (record.run_id, self.controller.revision)
        if self._heat is None or self._heat[0] != key:
            arrays = session.run_arrays(record.run_id)
            if arrays is None:
                self.overlay_note.setText(
                    "Deviation overlay not shown: the run's results are missing."
                )
                return None
            from envelopelab.project.deviation import (
                envelope_deviation,
                interpolate_on_mesh,
                panel_deviation,
            )
            from envelopelab.project.gore_design import display_surface

            design = session.design
            positions, triangles = arrays["positions"], arrays["triangles"]
            nodes = envelope_deviation(design, positions)
            surface = display_surface(design, HEAT_PER_GORE, HEAT_PER_ROW)
            values = interpolate_on_mesh(surface.points, positions, triangles, nodes)
            rows = list(self.rows_by_letter().values())
            grids = panel_deviation(design, rows, values, HEAT_PER_GORE, HEAT_PER_ROW)
            finite = nodes[np.isfinite(nodes)]
            limit = max(float(np.abs(finite).max()), 1e-3) if finite.size else 1e-3
            note = (
                f"Deviation from design, {record.solver_label} run of "
                f"{record.created:%Y-%m-%d %H:%M}: red outside, blue inside, "
                f"\u00b1{1000 * limit:.0f} mm full scale (from {1000 * finite.min():.0f} to "
                f"{1000 * finite.max():.0f} mm at the run's nodes). Each row shows, at each "
                "point, the gore that deviates most; hover a panel for which."
            )
            self._heat = (key, {g.row: g for g in grids}, note)
            self._heat_limit = limit
        self.overlay_note.setText(self._heat[2])
        return self._heat[1], self._heat_limit

    def _draw_heat(self, container: QGraphicsItem, grid: PanelDeviation, limit: float) -> None:
        """Colour one panel row by its deviation grid (under its outline and markings)."""
        # The fabric fill would cover the colours: the overlay replaces it.
        for child in container.childItems():
            if not isinstance(child, QGraphicsPolygonItem):
                continue
            if child.brush().style() != Qt.BrushStyle.NoBrush:
                child.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        for tri in grid.triangles:
            corner = grid.values[tri]
            value = float(np.nanmean(corner)) if np.isfinite(corner).any() else math.nan
            if math.isnan(value):
                color = QColor("#c7c7c7")
            else:
                r, g, b = diverging_rgb(value / limit)
                color = QColor.fromRgbF(r, g, b, 0.85)
            poly = QGraphicsPolygonItem(_polygon(grid.points[tri], 0.0, True), container)
            poly.setBrush(QBrush(color))
            poly.setPen(QPen(Qt.PenStyle.NoPen))
            poly.setZValue(-0.5)
            gores = sorted({int(g) for g in grid.gore[tri]})
            poly.setToolTip(
                f"Row {grid.row}: {1000 * value:+.0f} mm "
                f"({'outside' if value > 0 else 'inside'} the design), worst of the gores "
                f"here: gore {', '.join(map(str, gores))}"
            )

    def roll_text(self, letter: str) -> str:
        """How row ``letter``'s 1:1 page goes on the print roll, in words."""
        fits = [f for f in self.controller.envelope_piece_fits() if f.row == letter]
        if not fits:
            return "-"
        roll = self.controller.prefs.print_roll_width
        fit = max(fits, key=lambda f: f.across)
        each = "each half: " if len(fits) > 1 else ""
        if not fit.fits:
            return (
                f"LARGER THAN THE {roll * 1000:.0f} mm ROLL ({each}{fit.across * 1000:.0f} mm "
                "across at its narrowest)"
            )
        return (
            f"{each}{fit.across * 1000:.0f} mm across the {roll * 1000:.0f} mm roll, "
            f"{fit.along * 1000:.0f} mm along it; {fit.turn}"
        )

    def _origins(self, pieces: list[_Piece]) -> list[QPointF]:
        """Scene origin of every piece: stacked as the assembled gore, or side by side on
        shelves that fill the view (:func:`~envelopelab_app.pattern_layout.shelf_layout`)."""
        if self.layout_mode.currentData() == "assembled":
            return [QPointF(0.0, -p.stacked_y) for p in pieces]
        boxes = [_box(p.outline, 0.0) for p in pieces]
        viewport = self.view.viewport()
        aspect = viewport.width() / viewport.height() if viewport.height() > 0 else 1.6
        self._layout_aspect = aspect
        layout = shelf_layout([(b.width(), b.height()) for b in boxes], aspect, GAP)
        # Scene y grows downward, as the shelves do; a piece's box is placed with its
        # top-left corner at the shelf position.
        return [
            QPointF(x - box.left(), top - box.top())
            for (x, top), box in zip(layout.positions, boxes, strict=True)
        ]

    def _layout_changed(self, _index: int) -> None:
        self.refresh()
        self.fit()

    def relayout_for_view(self) -> None:
        """Re-place the pieces when the view's shape has changed enough to matter."""
        if self.layout_mode.currentData() == "assembled":
            return
        viewport = self.view.viewport()
        if viewport.height() <= 0:
            return
        aspect = viewport.width() / viewport.height()
        if abs(aspect - self._layout_aspect) > 0.1 * self._layout_aspect:
            self.refresh()
            self.fit()

    def _draw_row(
        self, row: PanelRow, ann: RowPattern, dx: float, stale: bool, selected: bool, n: int
    ) -> None:
        scene = self.view.scene()
        session = self.controller.session
        assert session is not None
        grey = QColor("#9e9e9e")
        cut = QGraphicsPolygonItem(_polygon(row.cut_outline, dx))
        pen = QPen(grey if stale else QColor("#333333"), 0, Qt.PenStyle.DashLine)
        cut.setPen(pen)
        scene.addItem(cut)
        manual = ann.manual_outline
        finished_pts = np.asarray(manual.points) if manual is not None else row.finished_outline
        finished = QGraphicsPolygonItem(_polygon(finished_pts, dx))
        zone = row_zone(session.design, session.patterns, row.label)
        finished.setBrush(QBrush(QColor(200, 200, 200, 60) if stale else self._zone_color(zone)))
        color = QColor("#d62728") if manual is not None else (grey if stale else QColor("#1f3b57"))
        finished.setPen(QPen(color, 3 if selected else 1.5))
        finished.pen().setCosmetic(True)
        pen2 = finished.pen()
        pen2.setCosmetic(True)
        finished.setPen(pen2)
        scene.addItem(finished)
        text = ann.label_text or f"PANEL {row.label} x{n}"
        allowance = row_allowance(session.design, session.patterns, row.label)
        if row.label in half_gore_rows(session.design):
            # Half gores: the centre seam the two halves are sewn along.
            centre = half_panel(row, allowance)[1].edges["centre"]
            seam = QPen(QColor(ROLL_EDGE), 2, Qt.PenStyle.DashDotLine)
            seam.setCosmetic(True)
            scene.addLine(
                dx + float(centre[0, 0]),
                -float(centre[0, 1]),
                dx + float(centre[-1, 0]),
                -float(centre[-1, 1]),
                seam,
            ).setToolTip(f"row {row.label}: cut as two half gores, sewn along this line")
            text += " (2 half gores)"
        label = QGraphicsSimpleTextItem(text)
        font = label.font()
        font.setPointSizeF(7.5)
        label.setFont(font)
        label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        label.setPos(dx - 0.25 * row.bottom_width, -row.finished_height * 0.6)
        label.setToolTip(f"{text}; zone {zone}; seam allowance {allowance * 1000:g} mm")
        scene.addItem(label)
        finished.setToolTip(label.toolTip())
        if manual is not None:
            flag = QGraphicsSimpleTextItem("MANUAL OVERRIDE")
            flag.setBrush(QBrush(QColor("#d62728")))
            flag.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            flag.setPos(dx - 0.3, -row.finished_height * 0.9)
            scene.addItem(flag)
        # Grain arrow at mid-height.
        a = math.radians(ann.grain_angle_deg)
        length = 0.25 * max(row.bottom_width, row.top_width, 0.2)
        cx, cy = dx, -row.finished_height * 0.3
        tip = QPointF(cx + length * math.cos(a), cy - length * math.sin(a))
        tail = QPointF(cx - length * math.cos(a), cy + length * math.sin(a))
        arrow = QPainterPath(tail)
        arrow.lineTo(tip)
        for side in (+1, -1):
            b = a + math.pi + side * 0.4
            arrow.moveTo(tip)
            arrow.lineTo(tip.x() + 0.3 * length * math.cos(b), tip.y() - 0.3 * length * math.sin(b))
        grain = QGraphicsPathItem(arrow)
        gp = QPen(QColor("#2ca02c"), 2)
        gp.setCosmetic(True)
        grain.setPen(gp)
        grain.setToolTip(f"grain {ann.grain_angle_deg:g}°")
        scene.addItem(grain)
        # Notches: short ticks into the finished outline.
        edges = self._edges(row)
        for notch in ann.notches:
            p0, p1 = edges[notch.edge]
            px = p0 + (p1 - p0) * notch.position
            tick = QPainterPath(QPointF(px[0] + dx, -px[1]))
            direction = (
                np.array([1.0, 0.0])
                if notch.edge == "left"
                else (
                    np.array([-1.0, 0.0])
                    if notch.edge == "right"
                    else (np.array([0.0, 1.0]) if notch.edge == "bottom" else np.array([0.0, -1.0]))
                )
            )
            end = px + 0.08 * direction
            tick.lineTo(QPointF(end[0] + dx, -end[1]))
            item = QGraphicsPathItem(tick)
            np_ = QPen(QColor("#ff7f0e"), 2)
            np_.setCosmetic(True)
            item.setPen(np_)
            item.setToolTip(f"notch {notch.edge} {notch.position:.2f}")
            scene.addItem(item)
        for tape in ann.tape_paths:
            path = QPainterPath(QPointF(tape.points[0][0] + dx, -tape.points[0][1]))
            for px_, py_ in tape.points[1:]:
                path.lineTo(QPointF(px_ + dx, -py_))
            item = QGraphicsPathItem(path)
            tp = QPen(QColor("#ff7f0e"), 4)
            tp.setCosmetic(True)
            item.setPen(tp)
            item.setToolTip(f"tape {tape.name}")
            scene.addItem(item)
        for i, feature in enumerate(ann.feature_locations):
            marker = FeatureMarker(self.view, row.label, i, feature.radius)
            marker.setPos(QPointF(feature.x + dx, -feature.y))
            marker.setToolTip(f"feature {feature.feature} (r {feature.radius:g} m)")
            scene.addItem(marker)
        if selected and self.edit_outline.isChecked():
            points = manual.points if manual is not None else editable_outline(row)
            self.view.edit_letter = row.label
            for i, (px_, py_) in enumerate(points):
                handle = OutlineHandle(self.view, i, QPointF(px_ + dx, -py_))
                scene.addItem(handle)
                self.view.handles.append(handle)

    def _in_container(self, origin: QPointF, draw: Callable[[], object]) -> QGraphicsRectItem:
        """Run ``draw`` (which adds items in panel coordinates) and move what it added into
        a container item at ``origin`` (scene coordinates, m)."""
        scene = self.view.scene()
        before = set(scene.items())
        draw()
        container = QGraphicsRectItem()
        container.setPen(QPen(Qt.PenStyle.NoPen))
        scene.addItem(container)
        container.setPos(origin)
        for item in scene.items():
            if item not in before and item is not container and item.parentItem() is None:
                item.setParentItem(container)
        return container

    def _grow(self, outline: np.ndarray, origin: QPointF) -> None:
        bounds = _box(outline, 0.0).translated(origin)
        self.view.content_rect = self.view.content_rect.united(bounds)

    def _parachute_pieces(self, y: float, stale: bool) -> list[_Piece]:
        """The parachute's radial panel on top of the rows and its centre panel above it
        in the assembled stack (read-only; placed from the Rigging panel)."""
        rigging = self.controller.rigging
        session = self.controller.session
        if rigging is None or session is None:
            return []
        design = session.design
        pr = rigging.parachute
        if pr is None or pr.panel is None or design.parachute is None:
            return []
        zone = design.parachute.zone or next(iter(design.zones), "")
        centre = pr.centre_panel
        top = "the centre panel" if centre is not None else "the centre ring or apex"
        radial = pr.panel

        def draw_radial(origin: QPointF) -> None:
            self.parachute_item = self._piece(
                radial,
                f"PARACHUTE x{pr.panel_count}",
                zone,
                origin,
                stale,
                f"edge at the bottom, {top} at the top; shroud and centralising lines at "
                "each side seam's bottom end",
            )

        pieces = [_Piece(radial.cut_outline, y, draw_radial, "parachute gore")]
        if centre is not None:
            radius = 0.5 * centre.diameter + centre.allowance
            above = float(radial.cut_outline[:, 1].max()) + GAP + radius

            def draw_centre(origin: QPointF) -> None:
                self.centre_item = self._piece(
                    centre,
                    "PARACHUTE CENTRE x1",
                    zone,
                    origin,
                    stale,
                    f"sewn round its edge ({centre.seam_length:.3f} m) to the tops of the "
                    f"{pr.panel_count} radial panels",
                )

            pieces.append(_Piece(centre.cut_outline, y + above, draw_centre, "parachute centre"))
        return pieces

    def _piece(
        self,
        panel: PanelRow | CentrePanel,
        text: str,
        zone: str,
        origin: QPointF,
        stale: bool,
        note: str,
    ) -> QGraphicsPolygonItem:
        """Draw a read-only piece with its origin (a panel's finished bottom seam, the centre
        panel's centre) at ``origin`` (scene coordinates, m)."""
        drawn: list[QGraphicsPolygonItem] = []
        self._in_container(
            origin, lambda: drawn.append(self._draw_piece(panel, text, zone, stale, note))
        )
        return drawn[0]

    def _draw_piece(
        self, panel: PanelRow | CentrePanel, text: str, zone: str, stale: bool, note: str
    ) -> QGraphicsPolygonItem:
        scene = self.view.scene()
        grey = QColor("#9e9e9e")
        cut = QGraphicsPolygonItem(_polygon(panel.cut_outline, 0.0))
        cut.setPen(QPen(grey if stale else QColor("#333333"), 0, Qt.PenStyle.DashLine))
        scene.addItem(cut)
        finished = QGraphicsPolygonItem(_polygon(panel.finished_outline, 0.0))
        finished.setBrush(QBrush(QColor(200, 200, 200, 60) if stale else self._zone_color(zone)))
        pen = QPen(grey if stale else QColor("#9467bd"), 1.5)
        pen.setCosmetic(True)
        finished.setPen(pen)
        finished.setToolTip(f"{text}; zone {zone}; {note}")
        scene.addItem(finished)
        label = QGraphicsSimpleTextItem(text)
        font = label.font()
        font.setPointSizeF(7.5)
        label.setFont(font)
        label.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        if isinstance(panel, PanelRow):
            label.setPos(-0.25 * panel.bottom_width, -panel.finished_height * 0.4)
        else:
            label.setPos(-0.3 * panel.diameter, 0.0)
        label.setToolTip(finished.toolTip())
        scene.addItem(label)
        return finished

    @staticmethod
    def _edges(row: PanelRow) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        e = row.right_edge
        br, tr = e[0], e[-1]
        bl, tl = br * np.array([-1.0, 1.0]), tr * np.array([-1.0, 1.0])
        return {"right": (br, tr), "left": (bl, tl), "bottom": (bl, br), "top": (tl, tr)}

    # -- form ---------------------------------------------------------------------------

    def _half_gore_toggled(self, on: bool) -> None:
        letter = self.selected_letter()
        if self._updating or letter is None:
            return
        if self.controller.edit("set_half_gores", [letter], on) is None:
            self.refresh()

    def _fill_form(self) -> None:
        session = self.controller.session
        letter = self.selected_letter()
        enabled = session is not None and letter is not None and self.controller.is_gore
        for w in (
            self.label_text,
            self.grain,
            self.zone,
            self.row_allowance,
            self.default_allowance,
            self.half_gore,
        ):
            w.setEnabled(enabled)
        if not enabled or session is None or letter is None:
            self.row_label.setText("-")
            return
        design = session.design
        ann = session.patterns.row(letter)
        self.row_label.setText(letter)
        # Every value of the form acts on this row (the 3D view draws it, hints module);
        # the design's default seam allowance on every seam.
        set_hint(self.form_box, f"row:{letter}")
        set_hint(self.default_allowance, "field:seam_types.0.allowance")
        self.half_gore.setChecked(letter in half_gore_rows(design))
        text = self.roll_text(letter)
        self.roll_label.setText(text)
        self.roll_label.setStyleSheet(
            f"color: {OVERSIZE_TEXT}; font-weight: bold;" if text.startswith("LARGER") else ""
        )
        self.label_text.setText(ann.label_text or "")
        self.grain.setValue(ann.grain_angle_deg)
        self.zone.clear()
        self.zone.addItem(f"(design default: {next(iter(design.zones), '-')})", None)
        for zone in design.zones:
            self.zone.addItem(zone, zone)
        # The row's own zone (None: it uses the design's first zone).
        own = ann.zone
        if own is None and design.gores is not None:
            own = next((r.zone for r in design.gores.panel_rows if r.letter == letter), None)
        self.zone.setCurrentIndex(max(0, self.zone.findData(own)))
        self.default_allowance.setValue(default_allowance(design) * 1000)
        self.row_allowance.setValue(
            -1.0 if ann.seam_allowance is None else ann.seam_allowance * 1000
        )
        self.feature.clear()
        for i, f in enumerate(design.features):
            self.feature.addItem(f"{i}: {f.type}", i)
        self.clear_override.setEnabled(ann.manual_outline is not None)
        self._fill_side(letter, ann)
        self.marks.clear()
        entries = [
            *(
                ("notches", i, f"notch {n.edge} at {n.position:.2f}")
                for i, n in enumerate(ann.notches)
            ),
            *(("tape_paths", i, f"tape path {p.name}") for i, p in enumerate(ann.tape_paths)),
            *(
                ("feature_locations", i, f"feature {f.feature}, radius {f.radius:g} m")
                for i, f in enumerate(ann.feature_locations)
            ),
        ]
        for kind, index, text in entries:
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, (kind, index))
            self.marks.addItem(item)
        row = self.rows_by_letter().get(letter)
        if row is not None:
            self.tape_y.setMaximum(row.finished_height)

    def _row_edit(self, values: dict[str, object], text: str) -> None:
        letter = self.selected_letter()
        if letter is not None and not self._updating:
            self.controller.set_row_pattern(letter, values, f"Row {letter}: {text}")

    def _label_edited(self) -> None:
        self._row_edit({"label_text": self.label_text.text().strip() or None}, "label")

    def _grain_edited(self) -> None:
        self._row_edit({"grain_angle_deg": float(self.grain.value())}, "grain direction")

    def _zone_edited(self) -> None:
        letter = self.selected_letter()
        if letter is not None and not self._updating:
            self.controller.edit("set_row_zone", letter, self.zone.currentData())

    def _default_allowance_edited(self) -> None:
        if not self._updating:
            self.controller.edit("set_seam_allowance", self.default_allowance.value() / 1000)

    def _row_allowance_edited(self) -> None:
        value = self.row_allowance.value()
        letter = self.selected_letter()
        if self._updating or letter is None:
            return
        if value < 0:
            self._row_edit({"seam_allowance": None}, "seam allowance default")
        else:
            self.controller.edit("set_seam_allowance", value / 1000, letter)

    def _add_notch(self) -> None:
        session = self.controller.session
        letter = self.selected_letter()
        if session is None or letter is None:
            return
        notches = [n.model_dump() for n in session.patterns.row(letter).notches]
        notches.append({"edge": self.notch_edge.currentText(), "position": self.notch_pos.value()})
        self._row_edit({"notches": notches}, "add notch")

    def _add_tape(self) -> None:
        session = self.controller.session
        letter = self.selected_letter()
        row = self.rows_by_letter().get(letter or "")
        if session is None or letter is None or row is None:
            return
        y = self.tape_y.value()
        half = float(np.interp(y, row.right_edge[:, 1], row.right_edge[:, 0]))
        tapes = [t.model_dump() for t in session.patterns.row(letter).tape_paths]
        tapes.append(
            {"name": f"tape {len(tapes) + 1}", "points": [(-0.8 * half, y), (0.8 * half, y)]}
        )
        self._row_edit({"tape_paths": tapes}, "add tape path")

    def _add_feature(self) -> None:
        session = self.controller.session
        letter = self.selected_letter()
        row = self.rows_by_letter().get(letter or "")
        if session is None or letter is None or row is None:
            return
        if self.feature.currentData() is None:
            self.controller.editRejected.emit("the design has no features to place")
            return
        feats = [f.model_dump() for f in session.patterns.row(letter).feature_locations]
        feats.append(
            {
                "feature": int(self.feature.currentData()),
                "x": 0.0,
                "y": row.finished_height / 2,
                "radius": self.feature_r.value(),
            }
        )
        self._row_edit({"feature_locations": feats}, "place feature")

    def _remove_mark(self) -> None:
        session = self.controller.session
        letter = self.selected_letter()
        item = self.marks.currentItem()
        if session is None or letter is None or item is None:
            return
        self.remove_mark(*item.data(Qt.ItemDataRole.UserRole))

    def remove_mark(self, kind: str, index: int) -> None:
        """Remove one notch, tape path or feature location of the selected row."""
        session = self.controller.session
        letter = self.selected_letter()
        if session is None or letter is None:
            return
        marks = [m.model_dump() for m in getattr(session.patterns.row(letter), kind)]
        del marks[index]
        self._row_edit({kind: marks}, f"remove {kind.replace('_', ' ')} entry")

    def _clear_annotations(self) -> None:
        self._row_edit({"notches": [], "tape_paths": [], "feature_locations": []}, "clear marks")

    def _clear_override(self) -> None:
        letter = self.selected_letter()
        if letter is not None:
            self.controller.edit("clear_manual_outline", letter)

    def _fill_side(self, letter: str, ann: RowPattern) -> None:
        """Show the row's side curve, when its outline is shaped by one."""
        manual = ann.manual_outline
        side = None if manual is None else manual.side
        self.side_start.setVisible(side is None)
        self.side_box.setVisible(side is not None)
        if side is None:
            self.side_view.set_path(None)
            self._side_of = None
            return
        self.side_view.set_path(side.path(), fit=self._side_of != letter)
        self._side_of = letter

    def _start_side(self) -> None:
        letter = self.selected_letter()
        if letter is not None:
            self.controller.edit("set_manual_side", letter)

    def _side_edited(self, path: Any) -> None:
        letter = self.selected_letter()
        if letter is None:
            return
        side = CurveSpec.of(path).model_dump(mode="json")
        if not self.controller.edit("set_manual_side", letter, side):
            self._fill_form()  # refused: the stored side again

    def _toggle_edit(self, on: bool) -> None:
        if on and self.controller.artifact_status("patterns") != "current":
            self.controller.regenerate_patterns()
        self.refresh()
