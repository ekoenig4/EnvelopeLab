"""3D view: design surface, rigging, rest mesh, preview and CalculiX results, reference mesh.

Every layer has its own colour and a label naming where it comes from; a stale or
unconverged layer says so in its label (and is drawn grey or hatched), so a result is never
mistaken for another solver's or for a current one. The layer list is always available;
the PyVista renderer (orbit, zoom, section plane, picking of zones and tapes, spline
widget for the profile, dragging special shapes over the envelope) is used when PyVista,
pyvistaqt and OpenGL are available and the 3D view is enabled in the preferences.

Dragging a special shape: with **Drag special shapes** on, pressing the left button on a
shape and moving the mouse slides the shape's base point over the design surface. An
outline of its footprint follows the cursor (computed by
:func:`envelopelab.project.shapes.footprint_preview`; the shape itself is not re-placed
while dragging), and releasing the button moves the shape there as one undo step. A press
anywhere else orbits the camera as usual.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from html import escape
from typing import Any

import numpy as np
from PySide6.QtCore import QEvent, QKeyCombination, QObject, QSettings, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPixmap,
    QShortcut,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from envelopelab.assembly.spec import parse_instance_id
from envelopelab.project.colours import (
    envelope_face_colours,
    face_halves,
    shape_face_colours,
)
from envelopelab.project.deviation import interpolate_on_mesh
from envelopelab.project.gore_design import (
    DisplaySurface,
    control_arrays,
    display_surface,
    envelope_marks,
    panel_zone,
)
from envelopelab.project.model import SOLVER_LABELS, RunRecord
from envelopelab.project.run_fields import (
    FIELD_LABELS,
    SAFETY_FIELDS,
    missing_fields,
    run_fields,
    shape_missing_fields,
    shape_run_fields,
)
from envelopelab.project.shapes import (
    ShapePlacement,
    base_radius,
    display_offset,
    feed_hole_rings,
    footprint_preview,
    moved_points,
    placement_at,
    shape_fabrics,
)
from envelopelab.project.symmetry import axis_gore_label, symmetry_lines
from envelopelab.rigging.common import seam_azimuth
from envelopelab.solvers.model import seam_segments
from envelopelab.solvers.results import DEFAULT_REQUIRED_FOS, ResultField
from envelopelab_app.camera import (
    CameraPose,
    facing,
    fit_to_bounds,
    gore_centre_azimuth,
    gore_step,
    pose_from_dict,
    pose_to_dict,
    turn_about_axis,
    view_pose,
)
from envelopelab_app.controller import WorkspaceController
from envelopelab_app.navigation import Turntable
from envelopelab_app.placement_view import (
    NUDGE_STEPS_MM,
    actor_name,
    pose_shapes,
    reset_shape_poses,
)
from envelopelab_app.refresh import Refresher
from envelopelab_app.result_view import (
    CONTINUOUS_CMAP,
    Bands,
    RunState,
    banner_for,
    diverging_colors,
    failing_zone_names,
    fos_bands,
    wrinkle_bands,
)
from envelopelab_app.theme import STATUS_ORDER, STATUS_STYLES, StatusBanner

#: Layer colours (one per source, never shared).
LAYER_COLORS = {
    "design": "#8c8c8c",
    "rest": "#bcbd22",
    "envelopelab-preview": "#1f77b4",
    "calculix": "#ff7f0e",
    "reference": "#2ca02c",
    "rigging": "#9467bd",
    "shape": "#e7298a",
    "shape-simulated": "#7570b3",
    "marks": "#2b8cbe",
    "symmetry": "#00a087",
}
#: Line colours of the rigging layer, per element kind.
RIGGING_COLORS = {
    "parachute": "#9467bd",
    "shroud_lines": "#8c564b",
    "centralizing_lines": "#e377c2",
    "red_line": "#d62728",
    "flying_wires": "#17becf",
    "turning_vents": "#e7ba52",
    "scoop": "#843c39",
    "vertical_seams": "#1a1a1a",
    "horizontal_seams": "#4d4d4d",
    "panel_zones": "#2b8cbe",
    "tape_paths": "#1a1a1a",
    "feature_locations": "#e6550d",
    "feed_holes": "#ff00ff",
    "skin_seams": "#1a1a1a",
    "skin_rim": "#1a1a1a",
    "symmetry_axes": "#00a087",
}
#: Groups of the layer tree, in order: title and the layer kinds it holds.
LAYER_GROUPS = (
    ("Design", ("design", "marks", "symmetry", "shape")),
    ("Result", ("envelopelab-preview", "calculix", "shape-simulated", "rest")),
    ("Rigging", ("rigging",)),
    ("Reference", ("reference",)),
)
#: Short layer names by layer key (others: see :attr:`Layer.short`).
SHORT_NAMES = {
    "design": "Design surface",
    "marks": "Panel details",
    "symmetry": "Symmetry axes",
    "rigging": "Rigging",
    "rest": "Rest mesh",
    "envelopelab-preview": "Preview result",
    "calculix": "CalculiX result",
}
#: Layers drawn without mesh edges unless the display asks for them: the design surface
#: and the designed shapes (dense display grids), and the solved envelope and shapes,
#: drawn in the design's style so the inflated balloon compares with it. An unconverged
#: result keeps its red mesh edges.
SMOOTH_KINDS = ("design", "shape", "envelopelab-preview", "calculix", "shape-simulated")
#: Colour and actor name of the footprint outline shown while dragging a shape.
DRAG_COLOR = "#ff00ff"
DRAG_ACTOR = "shape-drag-outline"
#: Key of the legend among what the scene was drawn from (no actor has it).
LEGEND = "<legend>"
#: Colour of the selected element's highlight (as the placement views' selection).
SELECTION_COLOR = "#d6008f"
#: Colour of the hint: where the value pointed at or edited acts (as the placement views').
HINT_COLOR = "#ff8f00"
#: Line widths of polyline kinds (pixels); default 2.
LINE_WIDTHS = {
    "red_line": 4,
    "vertical_seams": 3,
    "horizontal_seams": 2,
    "panel_zones": 3,
    "tape_paths": 3,
    "feed_holes": 3,
    "skin_seams": 2,
    "skin_rim": 3,
    "symmetry_axes": 5,
}
#: Brightness of every second gore, so that neighbouring gores are told apart.
ALTERNATE_GORE_SHADE = 0.8


@dataclass
class ShapeDrag:
    """A special shape being dragged in the 3D view.

    Attributes
    ----------
    name : str
        Shape name.
    start, placement : ShapePlacement
        Placement when the drag began, and where the shape would go now (m, deg).
    outline : ndarray, shape (n, 3), optional
        Footprint preview at ``placement``, m (None until the mouse moves).
    """

    name: str
    start: ShapePlacement
    placement: ShapePlacement
    outline: np.ndarray | None = None


@dataclass
class Layer:
    """One displayed mesh.

    Attributes
    ----------
    key : str
        Unique id.
    kind : str
        ``design``, ``rest``, ``envelopelab-preview``, ``calculix``, ``reference``,
        ``rigging``, ``marks`` (panel zones, tape paths, feature locations), ``shape``
        (a special shape as designed) or ``shape-simulated``.
    label : str
        Text shown in the list and the scene legend.
    points : ndarray, shape (n, 3)
        m.
    faces : ndarray of int, shape (m, 3)
        Triangles.
    stale : bool
        Built from another design state than the current one.
    converged : bool
        False for an unconverged solve.
    visible : bool
        Shown.
    zones : list of str
        Zone name per triangle (for picking), optional.
    tapes : dict of str to ndarray
        Tape paths as node pairs, optional.
    polylines : dict of str to list of ndarray
        Line-only content (rigging, seams), m, keyed by element kind, optional.
    face_colors : ndarray of uint8, shape (m, 3), optional
        RGB colour per triangle (the design surface: row fabric, alternate gores shaded).
    """

    key: str
    kind: str
    label: str
    points: np.ndarray
    faces: np.ndarray
    stale: bool = False
    converged: bool = True
    visible: bool = True
    zones: list[str] = field(default_factory=list)
    tapes: dict[str, np.ndarray] = field(default_factory=dict)
    polylines: dict[str, list[np.ndarray]] = field(default_factory=dict)
    face_colors: np.ndarray | None = None

    @property
    def color(self) -> str:
        """Display colour (grey when stale)."""
        return "#c7c7c7" if self.stale else LAYER_COLORS[self.kind]

    @property
    def short(self) -> str:
        """Short name for the layer list, the legend and the Run list (the full
        description, :attr:`label`, is the tooltip)."""
        name = SHORT_NAMES.get(self.key)
        if name is not None:
            return name
        if self.key.startswith("shape-sim:"):
            solver = state_of(self.key)
            extra = "" if solver == PREVIEW_SOLVER else ", CalculiX"
            return f"{shape_name(self.key)} (inflated{extra})"
        if self.key.startswith("shape:"):
            return f"{self.key.removeprefix('shape:')} (designed)"
        if self.key.startswith("overlay:"):
            return f"{self.key.removeprefix('overlay:')} (overlay)"
        if self.kind == "reference" and "(" in self.label:
            return "Reference: " + self.label.split("(", 1)[1].rstrip(")")
        return self.label

    @property
    def display_name(self) -> str:
        """:attr:`short` with the layer's status when it is not a current result: never
        hidden in a tooltip (stale and unconverged layers say so on their row)."""
        parts = [self.short]
        if not self.converged:
            parts.append(f"{STATUS_STYLES['error'].symbol} not converged")
        if self.stale:
            parts.append(f"{STATUS_STYLES['stale'].symbol} stale")
        return "  ".join(parts)

    @property
    def legend_name(self) -> str:
        """:attr:`display_name` in plain text for the scene legend (VTK's font has no
        status symbols)."""
        flags = (("NOT CONVERGED", not self.converged), ("stale", self.stale))
        status = [word for word, on in flags if on]
        return f"{self.short} ({', '.join(status)})" if status else self.short


def _same(a: Any, b: Any) -> bool:
    """Whether two scene contents (nested tuples, lists and dicts of arrays and plain
    values) are equal; arrays kept from the last refresh are the same object."""
    if a is b:
        return True
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and np.array_equal(a, b)
    if isinstance(a, list | tuple) and isinstance(b, list | tuple):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def _surface_mesh(points: np.ndarray, faces: np.ndarray, rgb: np.ndarray | None = None) -> Any:
    """Triangles (points in m) as a PyVista mesh, with a colour each as ``rgb``."""
    import pyvista as pv

    cells = np.hstack([np.full((len(faces), 1), 3), faces]).ravel()
    mesh = pv.PolyData(np.asarray(points, dtype=float), cells)
    if rgb is not None:
        mesh.cell_data["rgb"] = rgb
    return mesh


def _edge_mesh(points: np.ndarray, edges: np.ndarray) -> Any:
    """Edges (node pairs of ``points``, m) as one PyVista line mesh."""
    import pyvista as pv

    lines = np.hstack([np.full((len(edges), 1), 2), edges]).ravel()
    return pv.PolyData(np.asarray(points, dtype=float), lines=lines)


def _merged_lines(polylines: list[Any]) -> Any:
    """All polylines of one kind as a single PyVista line mesh (None when empty)."""
    import pyvista as pv

    parts = [np.asarray(line, dtype=float) for line in polylines if len(line) >= 2]
    if not parts:
        return None
    points = np.vstack(parts)
    cells = []
    start = 0
    for part in parts:
        cells.append(np.concatenate([[len(part)], np.arange(start, start + len(part))]))
        start += len(part)
    return pv.PolyData(points, lines=np.concatenate(cells))


def _interactor(parent: QWidget) -> Any:
    """The PyVista Qt render widget, without its auto-update timer.

    pyvistaqt re-renders 5 times a second by default, changed or not. On a software
    OpenGL renderer (WSLg, Mesa llvmpipe) a frame of a large window takes about 0.1 s, so
    the timer alone kept the GUI thread half busy while the 3D view was shown. The panel
    renders after every change itself, and the interactor renders while the view is moved.
    """
    from pyvistaqt import QtInteractor

    return QtInteractor(parent, auto_update=False)


def pyvista_available() -> bool:
    """PyVista and pyvistaqt can be imported and a 3D view is allowed."""
    if os.environ.get("ENVELOPELAB_NO_3D"):
        return False
    try:
        import pyvista  # noqa: F401
        import pyvistaqt  # noqa: F401
    except ImportError:
        return False
    return True


#: Shown in place of the renderer when there is none.
NO_RENDERER_TEXT = (
    "3D rendering is not available (PyVista/OpenGL missing or disabled in the "
    "preferences). The layer list, the run details and the status banner still show "
    "every result, its source and its status."
)
#: Display modes of the surfaces (the toolbar's Display list).
DISPLAY_MODES = ("Shaded", "Shaded + mesh edges", "Wireframe")
#: "Colour by" entry that draws the result in its layer colour.
LAYER_COLOUR = "Layer colour"
#: Required fabric factor of safety used for the colour bands, and its source tag.
FOS_LIMIT = DEFAULT_REQUIRED_FOS
FOS_LIMIT_SOURCE = "assumed"
#: Fields shown in another unit than SI: key to (scale factor, unit).
DISPLAY_UNITS = {"displacement": (1000.0, "mm"), "deviation": (1000.0, "mm")}
#: Fields on a diverging colour map, symmetric about zero (blue inside, red outside).
DIVERGING_FIELDS = ("deviation",)
DIVERGING_CMAP = diverging_colors()
#: Scalar bar titles (short: the bar is narrow).
SHORT_TITLES = {
    "fos_warp": "FoS warp",
    "fos_weft": "FoS weft",
    "n1": "N1",
    "n2": "N2",
    "n_warp": "N warp",
    "n_weft": "N weft",
    "wrinkle_state": "Wrinkling",
    "displacement": "Displacement",
    "deviation": "Deviation, + outside",
}
#: Kinds of layers that are solver results (the toolbar's Run list).
RESULT_KINDS = ("envelopelab-preview", "calculix")
#: What the balloon is drawn as (the toolbar's Shape choice): every object as designed,
#: or as inflated by the latest preview or CalculiX run.
SHAPE_STATES: tuple[tuple[str, str], ...] = (
    ("Designed", "design"),
    ("Inflated (preview)", "envelopelab-preview"),
    ("Inflated (CalculiX)", "calculix"),
)
PREVIEW_SOLVER = "envelopelab-preview"


def sim_key(name: str, solver: str) -> str:
    """Layer key of special shape ``name`` inflated by ``solver``."""
    return f"shape-sim:{name}" if solver == PREVIEW_SOLVER else f"shape-sim:{name}@{solver}"


def shape_name(key: str) -> str:
    """The special shape (or overlay) of a ``shape:``, ``shape-sim:`` or ``overlay:`` key."""
    for prefix in ("shape-sim:", "shape:", "overlay:"):
        if key.startswith(prefix):
            name = key.removeprefix(prefix)
            return name.rsplit("@", 1)[0] if prefix == "shape-sim:" and "@" in name else name
    return key


def object_of(key: str) -> str:
    """The object on the balloon a layer draws (the Objects list's rows): ``envelope``,
    ``shape:<name>``, ``overlay:<name>``, or the layer itself (rigging, symmetry axes,
    the reference mesh, the rest mesh)."""
    if key in ("design", "marks", *RESULT_KINDS):
        return "envelope"
    if key.startswith(("shape:", "shape-sim:")):
        return "shape:" + shape_name(key)
    return key


def state_of(key: str) -> str | None:
    """The Shape state a layer belongs to (``design`` or a solver; None: every state)."""
    if key in RESULT_KINDS:
        return key
    if key.startswith("shape-sim:"):
        name = key.removeprefix("shape-sim:")
        return name.rsplit("@", 1)[1] if "@" in name else PREVIEW_SOLVER
    if key in ("reference", "rest"):
        return None
    return "design"


def _tool_button(text: str, tip: str, checkable: bool = True) -> QToolButton:
    """A button of the tool rail (checkable tools stay pressed while active)."""
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setAccessibleName(tip.split(":")[0])
    button.setCheckable(checkable)
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    return button


def _add_view_cube(plotter: Any) -> None:
    """The orientation cube in the corner of the view (click a face to look along it).

    It needs VTK 9.1 or newer; without it the view buttons and keys still work.
    """
    try:
        plotter.add_camera_orientation_widget()
    except (AttributeError, TypeError, ImportError):
        pass


def _swatch(color: str) -> QIcon:
    """A small square of ``color`` for the layer list."""
    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


#: View buttons: (key, label, shortcut). The number keys follow the numeric-keypad views of
#: common 3D programs (1 front, 3 side, 7 top; Ctrl for the opposite side).
VIEW_CONTROLS = (
    ("front", "Front", "1"),
    ("back", "Back", "Ctrl+1"),
    ("right", "Side", "3"),
    ("left", "Other side", "Ctrl+3"),
    ("top", "Top", "7"),
    ("bottom", "Into mouth", "Ctrl+7"),
    ("iso", "Isometric", "0"),
    ("fit", "Fit", "Home"),
)
VIEW_TIPS = {
    "front": "Look at the envelope from the front (along +y), mouth down",
    "back": "Look at the envelope from the back (along -y), mouth down",
    "right": "Look at the envelope from the side (along -x), mouth down",
    "left": "Look at the envelope from the other side (along +x), mouth down",
    "top": "Look down onto the crown",
    "bottom": "Look up into the mouth",
    "iso": "Three-quarter view from above",
    "fit": "Fit the whole scene in the current view direction",
}


class View3DPanel(QWidget):
    """The 3D view panel (see module docstring).

    Signals
    -------
    rerunRequested(str)
        The banner's action asks for a solve with this solver (``envelopelab-preview``
        or ``calculix``).
    nudged(float, float)
        Nudge the selected special shape: (round the envelope, up the tape), m.
    axisRequested()
        Place a symmetry axis (the Special shapes mode's live placement).
    """

    rerunRequested = Signal(str)  # noqa: N815 (Qt naming)
    nudged = Signal(float, float)
    axisRequested = Signal()  # noqa: N815 (Qt naming)

    def __init__(
        self,
        controller: WorkspaceController,
        enable_renderer: bool = True,
        defer_renderer: bool = False,
    ) -> None:
        super().__init__()
        self.controller = controller
        self.layers: dict[str, Layer] = {}
        #: Objects the user ticked in the Objects list (kept when the layers are rebuilt;
        #: unlisted objects are shown, the rest mesh is not).
        self.objects_checked: dict[str, bool] = {"rest": False}
        #: The latest run of each solver last seen (a new one switches the Shape to it).
        self._seen_runs: dict[str, str] | None = None
        self._seen_session: int | None = None
        self.plotter: Any = None
        self.layer_list = QTreeWidget()
        self.layer_list.setObjectName("layerList")
        self.layer_list.setHeaderHidden(True)
        self.layer_list.setIndentation(14)
        self.layer_list.itemChanged.connect(self._visibility_changed)
        # Tools: checkable buttons on the rail left of the view.
        self.section = _tool_button("Section", "Section plane: clip the result layers")
        self.section.toggled.connect(self.redraw)
        self.spline = _tool_button("Profile", "Edit profile (spline widget)")
        self.spline.toggled.connect(self.redraw)
        self.pick = _tool_button(
            "Probe", "Pick zones and tapes: click an element to show its zone and values"
        )
        self.pick.toggled.connect(self._toggle_pick)
        self.drag_shapes = _tool_button(
            "Drag",
            "Drag special shapes: press on a special shape and drag it over the envelope; "
            "release to place it (one undo step). Press elsewhere to orbit the camera.",
        )
        self.drag_shapes.toggled.connect(self._toggle_drag)
        self.drag: ShapeDrag | None = None
        #: The mouse navigation of the render widget (None without a renderer).
        self.turntable: Turntable | None = None
        reset = _tool_button("Reset", "Reset camera", checkable=False)
        reset.clicked.connect(self._reset_camera)
        rail = QWidget()
        rail.setObjectName("toolRail")
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(4, 4, 4, 4)
        rail_layout.setSpacing(4)
        for w in (self.pick, self.drag_shapes, self.spline, self.section, reset):
            rail_layout.addWidget(w)
        rail_layout.addStretch(1)
        # Toolbar: which run, what to colour by, how to draw.
        self.run_choice = QComboBox()
        self.run_choice.setObjectName("runChoice")
        self.run_choice.setToolTip("Result layer that the colour, banner and run details describe")
        self.run_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.run_choice.setMinimumContentsLength(24)
        self.run_choice.activated.connect(lambda _i: self._result_changed())
        self.field_choice = QComboBox()
        self.field_choice.setObjectName("fieldChoice")
        self.field_choice.setToolTip("Colour the chosen result by a field")
        self.field_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.field_choice.activated.connect(lambda _i: self._field_chosen())
        # Any change of field (chosen or set in code) shows or hides the design for it.
        self.field_choice.currentIndexChanged.connect(lambda _i: self._design_for_field())
        self.state_choice = QComboBox()
        self.state_choice.setObjectName("stateChoice")
        for text, state in SHAPE_STATES:
            self.state_choice.addItem(text, state)
        self.state_choice.setToolTip(
            "Draw every object as designed, or as inflated by the latest preview or "
            "CalculiX run (an object that run did not solve is drawn as designed, and its "
            "row says so). Tick the objects to draw in the Objects list."
        )
        self.state_choice.activated.connect(
            lambda _i: self.set_state(self.state_choice.currentData())
        )
        # The run whose results the colours, banner and details describe: the Shape's
        # solver (kept as a hidden list, chosen through the Shape).
        self.run_choice.setVisible(False)
        self.display_mode = QComboBox()
        self.display_mode.setObjectName("displayMode")
        self.display_mode.addItems(DISPLAY_MODES)
        self.display_mode.activated.connect(lambda _i: self.redraw())
        screenshot = QPushButton("Screenshot…")
        screenshot.setObjectName("screenshot")
        screenshot.setToolTip("Save the 3D view as a PNG image")
        screenshot.clicked.connect(self._screenshot_clicked)
        toolbar = QWidget()
        toolbar.setObjectName("panelToolbar")
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(8, 4, 8, 4)
        for text, choice in (
            ("Shape:", self.state_choice),
            ("Colour by:", self.field_choice),
            ("Display:", self.display_mode),
        ):
            bar.addWidget(QLabel(text))
            bar.addWidget(choice)
        bar.addStretch(1)
        bar.addWidget(screenshot)
        self.banner = StatusBanner()
        self.banner.actionTriggered.connect(self._banner_action)
        self._banner_request = ""
        # Viewpoints: standard views, one-gore turns about the envelope axis, projection.
        self.view_buttons: dict[str, QPushButton] = {}
        #: View keys and their actions, also caught on the render widget (VTK would take
        #: the key presses there: its 3 toggles stereo rendering).
        self.view_keys: dict[str, Callable[[], None]] = {}
        views = QHBoxLayout()
        views.setSpacing(2)
        views.addWidget(QLabel("View:"))
        for key, text, shortcut in VIEW_CONTROLS:
            button = QPushButton(text)
            button.setObjectName(f"view_{key}")
            button.setToolTip(f"{VIEW_TIPS[key]} (key {shortcut})")
            button.clicked.connect(lambda _c=False, k=key: self.set_view(k))
            self.view_buttons[key] = button
            views.addWidget(button)
            self.view_keys[shortcut] = partial(self.set_view, key)
        for step, text, shortcut, tip in (
            (-1, "◀ Gore", "4", "Turn the view one gore clockwise, seen from above"),
            (1, "Gore ▶", "6", "Turn the view one gore counter-clockwise, seen from above"),
        ):
            button = QPushButton(text)
            button.setObjectName("gore_prev" if step < 0 else "gore_next")
            button.setToolTip(f"{tip} (key {shortcut})")
            button.clicked.connect(lambda _c=False, n=step: self.turn_gores(n))
            self.view_buttons[button.objectName()] = button
            views.addWidget(button)
            self.view_keys[shortcut] = partial(self.turn_gores, step)
        self.orthographic = QCheckBox("Orthographic")
        self.orthographic.setToolTip(
            "Parallel projection: no perspective, so profiles and lengths can be compared (key 5)"
        )
        self.orthographic.toggled.connect(self._set_projection)
        self.view_keys["5"] = self.orthographic.toggle
        for sequence, action in self.view_keys.items():
            # The same key on the numeric keypad ("Num+7") as on the number row.
            keypad = f"Num+{sequence}" if sequence[-1].isdigit() else None
            for text in filter(None, (sequence, keypad)):
                QShortcut(QKeySequence(text), self, action).setContext(
                    Qt.ShortcutContext.WidgetWithChildrenShortcut
                )
        views.addWidget(self.orthographic)
        views.addStretch(1)
        # Seams and gores, a layer, and saved viewpoints.
        places = QHBoxLayout()
        places.setSpacing(4)
        self.seam_number = QSpinBox()
        self.seam_number.setObjectName("faceNumber")
        self.seam_number.setRange(1, 12)
        self.seam_number.setPrefix("No. ")
        self.seam_number.setToolTip("Seam or gore to face (numbered as in the rigging)")
        places.addWidget(QLabel("Seam/gore:"))
        places.addWidget(self.seam_number)
        for key, text, tip, action in (
            (
                "face_seam",
                "Face seam",
                "Look straight at the seam, running up the middle",
                lambda: self.face_seam(self.seam_number.value()),
            ),
            (
                "face_gore",
                "Face gore",
                "Look straight at the centre of the gore",
                lambda: self.face_gore(self.seam_number.value()),
            ),
            (
                "zoom_layer",
                "Zoom to layer",
                "Fit the view to the layer selected in the list",
                lambda: self.zoom_to_layer(self._selected_layer()),
            ),
        ):
            button = QPushButton(text)
            button.setObjectName(key)
            button.setToolTip(tip)
            button.clicked.connect(lambda _c=False, a=action: a())
            self.view_buttons[key] = button
            places.addWidget(button)
        places.addSpacing(12)
        places.addWidget(QLabel("Go to part:"))
        self.part_choice = QComboBox()
        self.part_choice.setObjectName("partChoice")
        self.part_choice.setToolTip("Fit the view to the envelope or a special shape")
        self.part_choice.activated.connect(self.go_to_part)
        places.addWidget(self.part_choice)
        places.addSpacing(12)
        self.saved_views = QComboBox()
        self.saved_views.setObjectName("savedViews")
        self.saved_views.setMinimumContentsLength(12)
        self.saved_views.setToolTip("Saved viewpoints of this project; choose one to go there")
        self.saved_views.activated.connect(
            lambda i: self.restore_view(self.saved_views.itemText(i))
        )
        save = QPushButton("Save view")
        save.setObjectName("save_view")
        save.setToolTip("Remember the current viewpoint under a name (kept per project)")
        save.clicked.connect(self._save_view_clicked)
        delete = QPushButton("Delete view")
        delete.setObjectName("delete_view")
        delete.clicked.connect(lambda: self.delete_view(self.saved_views.currentText()))
        self.view_buttons["save_view"] = save
        self.view_buttons["delete_view"] = delete
        places.addWidget(QLabel("Views:"))
        for widget in (self.saved_views, save, delete):
            places.addWidget(widget)
        places.addStretch(1)
        camera_bar = QWidget()
        camera_bar.setObjectName("cameraBar")
        camera_layout = QVBoxLayout(camera_bar)
        camera_layout.setContentsMargins(8, 4, 8, 4)
        camera_layout.setSpacing(2)
        camera_layout.addLayout(views)
        camera_layout.addLayout(places)
        camera_layout.addLayout(self._selection_bar())
        #: Where saved viewpoints are kept (the main window's settings); None keeps them
        #: for this session only.
        self.settings: QSettings | None = None
        self._session_views: dict[str, list[dict[str, object]]] = {}
        self.info = QLabel()
        self.info.setObjectName("probeInfo")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        # Side panel: layers, run details and the probe read-out.
        self.run_details = QLabel()
        self.run_details.setObjectName("runDetails")
        self.run_details.setWordWrap(True)
        self.run_details.setTextFormat(Qt.TextFormat.RichText)
        self.run_details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        side = QWidget()
        side.setObjectName("sidePanel")
        side.setMinimumWidth(280)
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(8, 8, 8, 8)
        side_title = QLabel("Objects")
        side_title.setObjectName("cardTitle")
        side_layout.addWidget(side_title)
        self.layer_list.setMinimumHeight(120)
        self.layer_list.setMaximumHeight(220)
        side_layout.addWidget(self.layer_list)
        for title, body in (("Run details", self.run_details), ("Probe", self.info)):
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            heading = QLabel(title)
            heading.setObjectName("cardTitle")
            card_layout.addWidget(heading)
            card_layout.addWidget(body)
            side_layout.addWidget(card)
        side_layout.addStretch(1)
        splitter = QSplitter()
        self.splitter = splitter
        self.renderer_widget: QWidget
        self._renderer_pending = enable_renderer and defer_renderer
        if self._renderer_pending:
            # Importing PyVista and starting OpenGL takes seconds; the window shows first
            # and the main window calls load_renderer() from its event loop.
            self.renderer_widget = QLabel("Loading the 3D view…")
            self.renderer_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        elif enable_renderer and pyvista_available():
            interactor = _interactor(self)
            interactor.installEventFilter(self)
            self.plotter = interactor
            self.renderer_widget = interactor
            _add_view_cube(interactor)
            self.turntable = Turntable(interactor)
        else:
            self.renderer_widget = QLabel(NO_RENDERER_TEXT)
            self.renderer_widget.setWordWrap(True)
            self.renderer_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        viewport = QWidget()
        viewport_layout = QHBoxLayout(viewport)
        viewport_layout.setContentsMargins(4, 4, 0, 4)
        viewport_layout.setSpacing(4)
        viewport_layout.addWidget(rail)
        self._viewport_layout = viewport_layout
        viewport_layout.addWidget(self.renderer_widget, 1)
        side_scroll = QScrollArea()
        side_scroll.setWidget(side)
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        side_scroll.setMinimumWidth(300)
        splitter.addWidget(viewport)
        splitter.addWidget(side_scroll)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        layout.addWidget(self.banner)
        layout.addWidget(splitter, 1)
        layout.addWidget(camera_bar)
        self.refresher = Refresher(
            self,
            self.refresh,
            lambda: controller.revision,
            (
                controller.stateChanged,
                controller.runsChanged,
                controller.artifactsChanged,
                controller.sessionChanged,
                controller.shapesChanged,
            ),
            defer_hidden=lambda: controller.defer_hidden,
        )
        self._reference_path: str | None = None
        #: Deviation interpolated onto the design surface, and what it was made for.
        self._deviation_cache: dict[str, tuple[tuple[Any, ...], np.ndarray]] = {}
        #: Fields of every part of the chosen run (layer key to fields), and why others
        #: are missing.
        self.part_fields: dict[str, dict[str, ResultField]] = {}
        #: The field the design visibility was last set for (see _design_for_field).
        self._last_field: str | None = None
        #: The user chose Layer colour in Colour by (kept when the list is refilled).
        self._layer_colour = False
        self.part_missing: dict[str, dict[str, str]] = {}
        #: Fields of the chosen result run (key to field), and why others are missing.
        self.fields: dict[str, ResultField] = {}
        self.missing: dict[str, str] = {}
        #: The selection highlighted (its key) and the one the view last turned to.
        self._highlight: Any = None
        self._faced: str | None = None
        controller.selectionChanged.connect(lambda _t: self.show_selection())
        controller.hintChanged.connect(self.show_hint)
        #: Layers kept from the last refresh by group: what they were built from, and them.
        self._built: dict[str, tuple[tuple[Any, ...], dict[str, Layer]]] = {}
        #: Each shape's designed skin, shift and feed holes as last drawn (see
        #: :meth:`_designed`).
        self._designed_shapes: dict[str, tuple[Any, ...]] = {}
        #: What each actor of the scene was drawn from (:meth:`_build_scene`); None when
        #: the next scene has to be built from scratch.
        self._drawn: dict[str, tuple[Any, ...]] | None = None
        #: Picks the point under the mouse while a shape is dragged.
        self._picker: Any = None
        self.refresh()

    def load_renderer(self) -> bool:
        """Start the deferred 3D renderer (see ``defer_renderer``); True when it runs."""
        if not self._renderer_pending:
            return self.plotter is not None
        self._renderer_pending = False
        if not pyvista_available():
            label = self.renderer_widget
            assert isinstance(label, QLabel)
            label.setText(NO_RENDERER_TEXT)
            label.setWordWrap(True)
            return False
        interactor = _interactor(self)
        interactor.installEventFilter(self)
        old = self.renderer_widget
        self._viewport_layout.replaceWidget(old, interactor)
        old.deleteLater()
        self.plotter = interactor
        self.renderer_widget = interactor
        _add_view_cube(interactor)
        self.turntable = Turntable(interactor)
        self.redraw()
        if self.drag_shapes.isChecked():
            self._toggle_drag(True)  # ticked before the renderer was there
        return True

    # -- layers -------------------------------------------------------------------------

    def refresh(self) -> None:
        """Rebuild the layers from the session (the visibility the user chose is kept; other
        layers take their default)."""
        self.layers = {}
        #: Run record of each result layer (key to record; shape simulations too).
        self._records: dict[str, Any] = {}
        #: A shape simulation layer's simulation and designed skin (envelope frame, m).
        self._shape_runs: dict[str, tuple[Any, Any]] = {}
        session = self.controller.session
        if session is not None:
            self._take(self._design_layers, "design", self._design_inputs())
            self._shape_layers()
            overlays = [o.model_dump(mode="json") for o in session.state.overlays]
            self._take(self._overlay_layers, "overlays", (self._design_inputs(), overlays))
        cache = self.controller.model_cache
        if session is not None and cache is not None:
            model = cache.built.model
            stale = self.controller.artifact_status("rest_mesh") != "current"
            zones = [model.zone_names[i] for i in model.tri_zone]
            self.layers["rest"] = Layer(
                "rest",
                "rest",
                "Rest mesh (as-sewn initial shape)" + (" [STALE]" if stale else ""),
                model.positions,
                model.triangles,
                stale=stale,
                zones=zones,
                tapes={c.name: c.edges for c in model.cables},
            )
        if session is not None and "rest" not in self.layers:
            # No solver model this session (the project was reopened): the rest mesh as
            # the latest current run saved it (its as-sewn initial shape).
            for record in reversed(session.project.runs):
                arrays = session.run_arrays(record.run_id)
                if arrays is None or "initial_positions" not in arrays:
                    continue
                if session.run_status(record) != "current":
                    continue
                self.layers["rest"] = Layer(
                    "rest",
                    "rest",
                    "Rest mesh (as-sewn initial shape, from run " + str(record.run_id) + ")",
                    arrays["initial_positions"],
                    arrays["triangles"],
                )
                break
        if session is not None:
            latest: dict[str, RunRecord] = {}
            for record in session.project.runs:
                latest[record.solver] = record
            for solver, record in latest.items():
                arrays = session.run_arrays(record.run_id)
                if arrays is None:
                    continue
                stale = session.run_status(record) != "current"
                converged = bool(record.converged)
                label = f"{SOLVER_LABELS[solver]} result, run {record.run_id}"
                if not converged:
                    label += " [NOT CONVERGED]"
                if stale:
                    label += " [STALE]"
                face_colors, seams = (
                    (None, {})
                    if stale
                    else self._result_style(arrays["positions"], arrays["triangles"], arrays)
                )
                self.layers[solver] = Layer(
                    solver,
                    solver,
                    label,
                    arrays["positions"],
                    arrays["triangles"],
                    stale,
                    converged,
                    polylines=seams,
                    face_colors=face_colors,
                )
                self._records[solver] = record
        if self._reference_path is not None:
            self._load_reference(self._reference_path)
        self._follow_new_runs()
        self._fill_results()
        if self.state() != "design":  # the colours describe the Shape's run
            index = self.run_choice.findData(self.state())
            if index >= 0 and self.run_choice.currentIndex() != index:
                self.run_choice.setCurrentIndex(index)
                self._update_fields()
        self._fill_states()
        self._apply_state()
        self._fill_list()
        self.seam_number.setMaximum(self._gore_count())
        self._fill_saved()
        self.redraw()

    def _take(
        self, build: Callable[[], dict[str, Layer]], what: str, inputs: tuple[Any, ...]
    ) -> None:
        """Add the layers ``build()`` makes, built again only when ``inputs`` (everything
        they are made from) changed since the last time: moving a special shape does not
        tessellate the envelope again (ADR-0089)."""
        kept = self._built.get(what)
        if kept is None or kept[0] != inputs:
            kept = self._built[what] = (inputs, build())
        for key, layer in kept[1].items():
            self.layers[key] = replace(layer)  # its own visibility, the same arrays

    def _design_inputs(self) -> tuple[Any, ...]:
        """Everything the envelope's own layers are drawn from: the design (without its
        dates and hash), the patterns, the symmetry axes, the fabrics' colours, the panel
        colours and the position units."""
        session = self.controller.session
        assert session is not None
        design = session.design.model_dump(by_alias=True, mode="json", exclude={"meta"})
        fabrics = []
        for fabric_id in sorted({f for f in session.design.zones.values() if f}):
            fabric = self.controller.fabrics.fabric(fabric_id)
            fabrics.append((fabric_id, None if fabric is None else fabric.color))
        colours = self._panel_colours()
        return (
            design,
            session.patterns.model_dump(mode="json"),
            [a.model_dump(mode="json") for a in session.state.symmetry_axes],
            fabrics,
            None if colours is None else colours.to_data(),
            self.controller.position_units,
        )

    def _design_layers(self) -> dict[str, Layer]:
        """The envelope's own layers: the design surface, the panel details, the symmetry
        axes and the rigging (none without a standard-gore design)."""
        layers: dict[str, Layer] = {}
        session = self.controller.session
        if session is None or session.design.gores is None:
            return layers
        try:
            surface = display_surface(session.design)
            n = session.design.gores.count
            gores = session.design.gores
            what = "profile"
            if gores.construction == "flat_chord":
                what = "profile, flat-chord gores with " + (
                    "crest loft"
                    if gores.crest_loft is not None
                    else "crest from the seam bows"
                    if any(r.bow_top for r in gores.panel_rows)
                    else "straight seams"
                )
            elif gores.loft is not None:
                what = "profile, lobe loft"
            layers["design"] = Layer(
                "design",
                "design",
                f"Design surface ({what}, current): {n} gores x "
                f"{len(surface.row_letters)} panel rows, seams dark",
                surface.points,
                surface.faces,
                polylines={
                    "vertical_seams": surface.vertical_seams,
                    "horizontal_seams": surface.horizontal_seams,
                },
                face_colors=self._face_colors(surface),
            )
        except ValueError:
            pass
        try:
            marks = envelope_marks(session.design, session.patterns, self.controller.rows())
        except ValueError:
            marks = {}
        if marks:
            parts = ", ".join(k.replace("_", " ") for k in marks)
            layers["marks"] = Layer(
                "marks",
                "marks",
                f"Panel details (design, current): {parts}",
                np.zeros((0, 3)),
                np.zeros((0, 3), dtype=np.int64),
                polylines=marks,
            )
        axes = session.state.symmetry_axes
        if axes:
            n = session.design.gores.count
            layers["symmetry"] = Layer(
                "symmetry",
                "symmetry",
                "Symmetry axes (design, current): "
                + ", ".join(
                    f"{a.name} ({axis_gore_label(a.line, n, self.controller.position_units)})"
                    for a in axes
                ),
                np.zeros((0, 3)),
                np.zeros((0, 3), dtype=np.int64),
                polylines={"symmetry_axes": symmetry_lines(session.design, axes)},
            )
        lines = self.controller.rigging_polylines()
        if lines:
            parts = ", ".join(k.replace("_", " ") for k in lines)
            layers["rigging"] = Layer(
                "rigging",
                "rigging",
                f"Parachute and rigging (design, current): {parts}",
                np.zeros((0, 3)),
                np.zeros((0, 3), dtype=np.int64),
                polylines=lines,
            )
        return layers

    # -- what each object is drawn as ----------------------------------------------------

    def state(self) -> str:
        """The Shape choice: ``design`` or a solver."""
        data = self.state_choice.currentData()
        return data if isinstance(data, str) else "design"

    def _has_state(self, state: str) -> bool:
        """Some object has a result of ``state`` (``design`` always)."""
        return state == "design" or any(state_of(k) == state for k in self.layers if k != "rest")

    def set_state(self, state: object) -> bool:
        """Draw every object ``design``, or inflated by solver ``state``'s latest run;
        False (nothing changes) when there is no such result yet."""
        state = state if state in {s for _, s in SHAPE_STATES} else "design"
        if not self._has_state(str(state)):
            label = dict((s, t) for t, s in SHAPE_STATES)[str(state)]
            self.info.setText(f"No result for {label} yet: run that solver first.")
            self.state_choice.setCurrentIndex(self.state_choice.findData(self.state()))
            return False
        self.state_choice.setCurrentIndex(self.state_choice.findData(state))
        if state != "design":
            index = self.run_choice.findData(state)
            if index >= 0 and self.run_choice.currentIndex() != index:
                self.run_choice.setCurrentIndex(index)
                self._update_fields()
        self._apply_state()
        self._fill_list()
        self.redraw()
        return True

    def object_layers(self, obj: str, state: str | None = None) -> list[str]:
        """Layers that draw object ``obj`` in ``state`` (default: the Shape choice): its
        layers of that state, else (not solved by that run) its designed ones; with a
        field drawn on the design (the deviation) its designed layers too."""
        state = self.state() if state is None else state
        members = [k for k in self.layers if object_of(k) == obj]
        stateful = [k for k in members if state_of(k) is not None]
        if not stateful:
            return members
        own = [k for k in members if state_of(k) == state]
        designed = [k for k in members if state_of(k) == "design"]
        if not own:
            return designed
        if state != "design" and self.field_choice.currentData() in DIVERGING_FIELDS:
            return own + designed  # the deviation is drawn on the design surface
        return own

    def objects(self) -> list[str]:
        """Every object with a layer, in the Objects list's order."""
        out: list[str] = []
        for key in self.layers:
            obj = object_of(key)
            if obj not in out:
                out.append(obj)
        rank = {"envelope": 0, "rigging": 3, "symmetry": 4, "reference": 5, "rest": 6}

        def order(obj: str) -> int:
            if obj.startswith("shape:"):
                return 1
            if obj.startswith("overlay:"):
                return 2
            return rank.get(obj, 7)

        return sorted(out, key=order)

    def _apply_state(self) -> None:
        """Every layer's visibility from the ticked objects and the Shape choice."""
        for layer in self.layers.values():
            layer.visible = False
        for obj in self.objects():
            if self.objects_checked.get(obj, True):
                for key in self.object_layers(obj):
                    self.layers[key].visible = True
        self.field_choice.setEnabled(self.state() != "design" and self.field_choice.count() > 1)

    def _fill_states(self) -> None:
        """Grey out the Shape choices without a result, saying why."""
        items = self.state_choice.model()
        for i, (text, state) in enumerate(SHAPE_STATES):
            ok = self._has_state(state)
            if isinstance(items, QStandardItemModel):
                item = items.item(i)
                if item is not None:
                    item.setEnabled(ok)
                    item.setToolTip(
                        "" if ok else f"No result yet: run {text.split('(')[-1].rstrip(')')} first"
                    )

    def _follow_new_runs(self) -> None:
        """A new run (of either solver, of the envelope or of a shape on its own) since the
        last refresh shows the balloon as it inflated it. Opening a project starts on its
        most up-to-date shape (:meth:`opening_state`) in Layer colour."""
        session = self.controller.session
        # Envelope runs, and shape simulations (a shape simulated on its own too).
        latest = {
            k: str(r.run_id)
            for k, r in self._records.items()
            if k in RESULT_KINDS or k.startswith("shape-sim:")
        }
        if session is None or id(session) != self._seen_session:
            self._seen_session = None if session is None else id(session)
            self._seen_runs = latest
            self._layer_colour = True
            self.field_choice.setCurrentIndex(0)
            opening = self.opening_state()
            self.state_choice.setCurrentIndex(self.state_choice.findData(opening))
            index = self.run_choice.findData(opening)
            if index >= 0:
                self.run_choice.setCurrentIndex(index)
            return
        new = [k for k, run in latest.items() if (self._seen_runs or {}).get(k) != run]
        self._seen_runs = latest
        if new:
            solver = state_of(new[-1]) or "design"
            self.state_choice.setCurrentIndex(self.state_choice.findData(solver))
            index = self.run_choice.findData(solver)
            if index >= 0:
                self.run_choice.setCurrentIndex(index)
        elif not self._has_state(self.state()):
            self.state_choice.setCurrentIndex(self.state_choice.findData("design"))

    def opening_state(self) -> str:
        """The Shape a project opens on: CalculiX's inflated envelope, else the preview's,
        else the design; the first whose latest run is current (not stale) and converged.
        An unconverged run is never shown by default."""
        for state in ("calculix", "envelopelab-preview"):
            layer = self.layers.get(state)
            if layer is not None and not layer.stale and layer.converged:
                return state
        return "design"

    def reopened(self) -> None:
        """Forget the project seen last: the next refresh opens it as a new project
        (:meth:`opening_state`, Layer colour)."""
        self._seen_session = None
        self._seen_runs = None

    def _overlay_layers(self) -> dict[str, Layer]:
        """Every overlay (appliqué, ADR-0056) as a patch on the design surface, in its
        panel colour (else the shape colour); one that cannot be laid is left out."""
        from envelopelab.project.colours import PanelRef
        from envelopelab.project.gore_design import display_points
        from envelopelab.project.overlays import overlay_layout, overlay_mesh

        layers: dict[str, Layer] = {}
        session = self.controller.session
        surface = self.controller.envelope_surface()
        if session is None or surface is None or session.design.gores is None:
            return layers
        design = session.design
        n = surface.gore_count

        def to_3d(g: np.ndarray, s: np.ndarray) -> np.ndarray:
            pts = np.asarray(display_points(design, s, 2.0 * math.pi * g / n), float)
            r = np.hypot(pts[:, 0], pts[:, 1])[:, None]
            pts[:, :2] *= (r + 0.01) / np.maximum(r, 1e-9)  # just outside the surface
            return pts

        colours = self._panel_colours()
        for spec in session.state.overlays:
            try:
                layout = overlay_layout(spec, surface)
            except ValueError:
                continue
            points, triangles = overlay_mesh(layout, surface, to_3d)
            colour = None if colours is None else colours.colour_of(PanelRef(spec.name, "A", 1))
            q = QColor(colour or LAYER_COLORS["shape"])
            rgb = np.tile([q.red(), q.green(), q.blue()], (len(triangles), 1)).astype(np.uint8)
            key = f"overlay:{spec.name}"
            layers[key] = Layer(
                key,
                "shape",
                f"Overlay {spec.name} (appliqué, as designed)",
                points,
                triangles,
                face_colors=rgb,
            )
        return layers

    def _shape_layers(self) -> None:
        """Special shapes as sewn: the latest simulation of each shape (the skin sewn from
        its cut pieces and inflated, kept with the project) and the designed shape, both
        drawn piece by piece in the skin fabric's colour with their seams. The designed
        layer starts hidden while a current simulation is shown."""
        from envelopelab.features.scene import designed_display

        service = self.controller.shapes
        session = self.controller.session
        design = self.controller.design
        host = design if design is not None and design.gores is not None else None
        inputs = None if session is None else self._design_inputs()
        self._designed_shapes = {
            k: v for k, v in self._designed_shapes.items() if k in service.keys
        }
        specs = {s.name: s for s in session.state.shapes} if session is not None else {}
        designed: dict[str, Any] = {}
        for name in service.keys:
            result = service.shown(name)  # the last placed design while it is updated
            if result is None or result.design is None:
                continue
            state = "updating" if service.updating(name) else "current"
            shown, points, lines = self._designed(name, result.design, host, inputs)
            designed[name] = shown
            holes = lines.get("feed_holes", [])
            motion = self.controller.shape_motion(name)
            if motion is not None:
                # Moved, and not placed there yet: the skin of the old place carried to the
                # new one, until its preview or placement arrives (ADR-0089).
                points = moved_points(motion, points)
                lines = {k: [moved_points(motion, x) for x in v] for k, v in lines.items()}
            layer = Layer(
                f"shape:{name}",
                "shape",
                f"Special shape {name} (as designed, {state})"
                + (f", {len(holes)} feed hole(s)" if holes else ""),
                points,
                shown.triangles,
                polylines=lines,
                face_colors=self._piece_colors(shown, specs.get(name), result.design),
            )
            self.layers[layer.key] = layer
        for (name, solver_key), sim in service.solver_simulations.items():
            result = service.shown(name)
            if name not in service.keys or result is None or result.design is None:
                continue
            placed = result.design  # the shape as placed now (offset and fabric)
            shown = sim.display
            shift = display_offset(host, placed) if host else np.zeros(3)
            stale = sim.key != service.current_simulation_key(name)
            converged = bool(sim.record.converged)
            solver = SOLVER_LABELS.get(sim.record.solver, sim.record.solver)
            label = f"Special shape {name} as sewn and inflated ({solver})"
            if not converged:
                label += " [NOT CONVERGED]"
            if stale:
                label += " [STALE]"
            key = sim_key(name, solver_key)
            self._records[key] = sim.record
            self._shape_runs[key] = (sim, designed.get(name) or designed_display(placed))
            self.layers[key] = Layer(
                key,
                "shape-simulated",
                label,
                shown.points + shift,
                shown.triangles,
                stale,
                converged,
                polylines=self._shifted_lines(shown, shift),
                face_colors=self._piece_colors(shown, specs.get(name), placed),
            )

    def _designed(
        self, name: str, placed: Any, host: Any, inputs: Any
    ) -> tuple[Any, np.ndarray, dict[str, list[np.ndarray]]]:
        """Shape ``name``'s designed skin, and its points and lines on the drawn envelope
        (display only), m; made again only when its placement or the envelope changed."""
        from envelopelab.features.scene import designed_display

        kept = self._designed_shapes.get(name)
        if kept is None or kept[0] is not placed or kept[1] != inputs:
            shown = designed_display(placed)
            shift = display_offset(host, placed) if host else np.zeros(3)
            lines = self._shifted_lines(shown, shift)
            holes = feed_hole_rings(host, placed) if host else []
            if holes:
                lines["feed_holes"] = holes
            kept = (placed, inputs, (shown, shown.points + shift, lines))
            self._designed_shapes[name] = kept
        out: tuple[Any, np.ndarray, dict[str, list[np.ndarray]]] = kept[2]
        return out

    @staticmethod
    def _shifted_lines(shown: Any, shift: np.ndarray) -> dict[str, list[np.ndarray]]:
        """Seams and rim of a shape display, moved by the display offset."""
        return {
            "skin_seams": [s + shift for s in shown.seams],
            "skin_rim": [shown.rim + shift] if len(shown.rim) else [],
        }

    def _piece_colors(self, shown: Any, spec: Any, placed: Any) -> np.ndarray | None:
        """Colour per triangle: the piece's panel colour (ADR-0055) where one is set, else
        the skin fabric's, every second piece darker (display only)."""
        session = self.controller.session
        if session is None or spec is None or session.design.gores is None:
            return None
        fabric_id = shape_fabrics(spec, session.design, session.patterns, placed)[1]
        fabric = self.controller.fabrics.fabric(fabric_id) if fabric_id else None
        color = QColor(fabric.color) if fabric is not None else QColor(LAYER_COLORS["shape"])
        if not color.isValid():
            color = QColor(LAYER_COLORS["shape"])
        rgb = np.tile(
            np.array([color.red(), color.green(), color.blue()], dtype=float),
            (len(shown.piece), 1),
        )
        rgb[shown.piece % 2 == 1] *= ALTERNATE_GORE_SHADE
        colours = self._panel_colours()
        if colours is not None:
            painted, mask = shape_face_colours(
                colours, spec.name, shown.piece, shown.pieces, getattr(shown, "tier", None)
            )
            rgb[mask] = painted[mask] * 255.0
        return np.asarray(np.round(rgb).astype(np.uint8))

    def _panel_colours(self) -> Any:
        """The panel colours to draw (ADR-0055; None: none, or not shown)."""
        session = self.controller.session
        if session is None or not self.controller.show_panel_colours:
            return None
        colours = session.state.colours
        return None if colours.is_empty() else colours

    def _face_colors(self, surface: DisplaySurface) -> np.ndarray:
        """Colour per triangle of the design surface (:meth:`_panel_rgb`)."""
        return self._panel_rgb(
            surface.row_letters, surface.face_row, surface.face_gore, surface.points, surface.faces
        )

    def _result_style(
        self,
        positions: np.ndarray,
        triangles: np.ndarray,
        arrays: dict[str, np.ndarray] | None = None,
    ) -> tuple[np.ndarray | None, dict[str, list[np.ndarray]]]:
        """Panel colours per triangle and the seams of a solved envelope, so it is drawn
        like the design: each triangle in its panel's colour (the panel it was cut from)
        and the sewn seams as dark lines on the solved positions. They come from the run's
        result file (``tri_row``, ``tri_gore``, ``seam_edges``:
        :func:`envelopelab.project.simulation.panel_arrays`), else from the current
        solver model (runs saved before the file kept them); (None, {}) without either."""
        session = self.controller.session
        if session is None or session.design.gores is None:
            return None, {}
        letters = [r.letter for r in session.design.gores.panel_rows]
        index = {letter: i for i, letter in enumerate(letters)}
        seams: dict[str, list[np.ndarray]] = {}
        if arrays is not None and "tri_row" in arrays and len(arrays["tri_row"]) == len(triangles):
            face_row = np.array([index.get(str(r), -1) for r in arrays["tri_row"]])
            face_gore = np.asarray(arrays["tri_gore"], dtype=np.int64)
            x = np.asarray(positions, dtype=np.float64)
            edges = np.asarray(arrays["seam_edges"], dtype=np.int64).reshape(-1, 2)
            vertical = np.asarray(arrays["seam_vertical"], dtype=bool)
            seams = {
                "vertical_seams": [x[e] for e in edges[vertical]],
                "horizontal_seams": [x[e] for e in edges[~vertical]],
            }
        else:
            model = self._current_model()
            cache = self.controller.model_cache
            if model is None or cache is None or cache.built.build.mesh is None:
                return None, {}
            mesh = cache.built.build.mesh
            if len(mesh.tri_instance) != len(triangles) or len(positions) != len(model.positions):
                return None, {}
            panels = [parse_instance_id(i) for i in mesh.instance_ids]
            inst_row = np.array([-1 if p is None else index.get(p[1], -1) for p in panels])
            inst_gore = np.array([0 if p is None else p[2] for p in panels])
            face_row = inst_row[mesh.tri_instance]
            face_gore = inst_gore[mesh.tri_instance]
            seams = seam_segments(model.seams, positions)
        known = (face_row >= 0) & (face_gore >= 1)
        rgb = np.tile(np.array([0xD9, 0xE7, 0xF5], dtype=np.uint8), (len(triangles), 1))
        if np.any(known):
            rgb[known] = self._panel_rgb(
                letters,
                face_row[known],
                face_gore[known],
                np.asarray(positions),
                np.asarray(triangles)[known],
            )
        return rgb, seams

    def _panel_rgb(
        self,
        row_letters: list[str],
        face_row: np.ndarray,
        face_gore: np.ndarray,
        points: np.ndarray,
        faces: np.ndarray,
    ) -> np.ndarray:
        """Colour per triangle: the panel's colour (ADR-0055) where one is set, else its
        fabric's: the panel's zone (a panel zone, else its row's), every second gore
        darker (display only). ``face_row`` indexes ``row_letters``; ``face_gore`` from 1."""
        session = self.controller.session
        assert session is not None
        design = session.design
        assert design.gores is not None
        n = design.gores.count
        palette = np.zeros((len(row_letters), n, 3))
        for i, letter in enumerate(row_letters):
            for g in range(1, n + 1):
                zone = panel_zone(design, session.patterns, letter, g)
                fabric_id = design.zones.get(zone, "")
                fabric = self.controller.fabrics.fabric(fabric_id) if fabric_id else None
                color = QColor(fabric.color) if fabric is not None else QColor("#d9e7f5")
                if not color.isValid():
                    color = QColor("#d9e7f5")
                palette[i, g - 1] = (color.red(), color.green(), color.blue())
        rgb = palette[face_row, face_gore - 1]
        rgb[face_gore % 2 == 0] *= ALTERNATE_GORE_SHADE
        colours = self._panel_colours()
        if colours is not None:
            painted, mask = envelope_face_colours(
                colours,
                row_letters,
                face_row,
                face_gore,
                face_halves(points, faces, n),
                [r.letter for r in design.gores.panel_rows if r.half_gore],
            )
            rgb[mask] = painted[mask] * 255.0
        return np.asarray(np.round(rgb).astype(np.uint8))

    def _object_name(self, obj: str) -> str:
        if obj == "envelope":
            return "Envelope"
        if obj.startswith("shape:"):
            return obj.removeprefix("shape:")
        if obj.startswith("overlay:"):
            return obj.removeprefix("overlay:")
        return SHORT_NAMES.get(obj) or (self.layers[obj].short if obj in self.layers else obj)

    def _object_row(self, obj: str) -> tuple[str, str, str]:
        """Text, tooltip and colour of object ``obj``'s row: its name and the status of
        what it is drawn as now (an unconverged or stale result says so on the row; an
        object the chosen run did not solve says it is drawn as designed)."""
        keys = self.object_layers(obj)
        name = self._object_name(obj)
        state = self.state()
        own = [k for k in keys if state_of(k) == state]
        shown = own[0] if own else (keys[0] if keys else None)
        if shown is None:
            return name, name, LAYER_COLORS["design"]
        layer = self.layers[shown]
        status = layer.display_name.removeprefix(layer.short)
        text = name + status
        if state != "design" and state_of(shown) == "design" and not own:
            solver = dict((s, t) for t, s in SHAPE_STATES)[state]
            text += f"  · designed (not in {solver.lower()})"
        tip = "\n".join(self.layers[k].label for k in keys)
        return text, tip, layer.color

    def _fill_list(self) -> None:
        """The Objects list: the envelope, the special shapes, the overlays, then the
        rigging, symmetry axes, reference and rest meshes, each with a check box (a
        group's box ticks all its objects). What they are drawn as is the Shape choice."""
        self.layer_list.blockSignals(True)
        self.layer_list.clear()
        groups: dict[str, QTreeWidgetItem] = {}
        for obj in self.objects():
            text, tip, colour = self._object_row(obj)
            item = QTreeWidgetItem([text])
            item.setToolTip(0, tip)
            item.setData(0, Qt.ItemDataRole.UserRole, obj)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = self.objects_checked.get(obj, True)
            item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            item.setIcon(0, _swatch(colour))
            title = (
                "Special shapes"
                if obj.startswith("shape:")
                else "Overlays"
                if obj.startswith("overlay:")
                else None
            )
            if title is None:
                self.layer_list.addTopLevelItem(item)
                continue
            group = groups.get(title)
            if group is None:
                group = QTreeWidgetItem([title])
                group.setData(0, Qt.ItemDataRole.UserRole, None)
                group.setFlags(group.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                font = group.font(0)
                font.setBold(True)
                group.setFont(0, font)
                self.layer_list.addTopLevelItem(group)
                groups[title] = group
            group.addChild(item)
        for group in groups.values():
            self._sync_group(group)
            group.setExpanded(True)
        self.layer_list.blockSignals(False)

    @staticmethod
    def _sync_group(group: QTreeWidgetItem) -> None:
        """A group's check box from its objects: all, none or some shown."""
        children = [group.child(i) for i in range(group.childCount())]
        states = {c.checkState(0) for c in children if c is not None}
        if states == {Qt.CheckState.Checked}:
            group.setCheckState(0, Qt.CheckState.Checked)
        elif states == {Qt.CheckState.Unchecked}:
            group.setCheckState(0, Qt.CheckState.Unchecked)
        else:
            group.setCheckState(0, Qt.CheckState.PartiallyChecked)

    def object_item(self, obj: str) -> QTreeWidgetItem | None:
        """The Objects list row of object ``obj`` (None when it is not listed)."""
        found = self.layer_list.findItems(
            "", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive
        )
        for item in found:
            if item.data(0, Qt.ItemDataRole.UserRole) == obj:
                return item
        return None

    def layer_item(self, key: str) -> QTreeWidgetItem | None:
        """The Objects list row of the object layer ``key`` draws."""
        return self.object_item(object_of(key))

    def select_layer(self, key: str) -> None:
        """Make the row of layer ``key``'s object the selected row."""
        item = self.layer_item(key)
        if item is not None:
            self.layer_list.setCurrentItem(item)

    def set_object_visible(self, obj: str, on: bool) -> None:
        """Tick or untick object ``obj`` (as its check box does)."""
        self.objects_checked[obj] = on
        self._apply_state()
        self._fill_list()
        self.redraw()

    def sim_key_for(self, name: str) -> str:
        """Layer key of special shape ``name`` inflated by the chosen run's solver."""
        return sim_key(name, self._result_key() or PREVIEW_SOLVER)

    def labels(self) -> dict[str, str]:
        """Layer key to label (as shown)."""
        return {k: layer.label for k, layer in self.layers.items()}

    def load_reference(self, path: str) -> None:
        """Show a reference mesh (OBJ, STL, PLY in m)."""
        self._reference_path = path
        self.refresh()

    def _load_reference(self, path: str) -> None:
        from envelopelab.io.reference_mesh import ReferenceMeshError, read_mesh

        try:
            mesh = read_mesh(path)
        except (OSError, ReferenceMeshError) as exc:
            self.info.setText(f"reference mesh not loaded: {exc}")
            self._reference_path = None
            return
        self.layers["reference"] = Layer(
            "reference",
            "reference",
            f"Reference mesh ({os.path.basename(path)})",
            mesh.vertices,
            mesh.triangles,
        )

    def _visibility_changed(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        # Update the rows in place: rebuilding the list here would delete the row whose
        # signal is being delivered (a crash).
        obj = item.data(0, Qt.ItemDataRole.UserRole)
        state = item.checkState(0)
        on = state == Qt.CheckState.Checked
        self.layer_list.blockSignals(True)
        try:
            if obj is None:  # a group: all its objects
                if state == Qt.CheckState.PartiallyChecked:
                    return
                for i in range(item.childCount()):
                    child = item.child(i)
                    if child is not None:
                        child.setCheckState(0, state)
                        self.objects_checked[str(child.data(0, Qt.ItemDataRole.UserRole))] = on
            else:
                self.objects_checked[str(obj)] = on
                parent = item.parent()
                if parent is not None:
                    self._sync_group(parent)
        finally:
            self.layer_list.blockSignals(False)
        self._apply_state()
        self.redraw()

    def _result_key(self) -> str | None:
        """Key of the result layer chosen in the toolbar (None without results)."""
        key = self.run_choice.currentData()
        return key if isinstance(key, str) and key in self.layers else None

    def _current_model(self) -> Any:
        """The solver model of the current design state (None when it is not current)."""
        cache = self.controller.model_cache
        if cache is None or self.controller.artifact_status("rest_mesh") != "current":
            return None
        return cache.built.model

    def _parts_of(self, key: str | None) -> list[str]:
        """Layer keys of a run's parts: its envelope result, then every special shape
        solved with it (its simulation's envelope run is this run)."""
        if key is None or key not in self.layers:
            return []
        record = self._records.get(key)
        out = [key]
        if record is not None:
            for shape_key, (sim, _) in sorted(self._shape_runs.items()):
                if getattr(sim.record, "envelope_run_id", None) == record.run_id:
                    out.append(shape_key)
        return out

    def parts(self) -> list[str]:
        """Layer keys of the chosen run's parts (see :meth:`_parts_of`)."""
        return self._parts_of(self._result_key())

    def part_name(self, key: str) -> str:
        """``Envelope`` or the special shape's name."""
        return shape_name(key) if key.startswith("shape-sim:") else "Envelope"

    def _fill_results(self) -> None:
        """Fill the Run list (one entry per solve: the envelope and the shapes solved with
        it), the Go-to-part list and the Colour-by list (keeping the user's choices where
        they still exist), then the fields, the banner and the run details."""
        chosen_run = self.run_choice.currentData()
        self.run_choice.blockSignals(True)
        self.run_choice.clear()
        for key in RESULT_KINDS:
            if key not in self.layers:
                continue
            result = self.layers[key]
            shapes = len(self._parts_of(key)) - 1
            plural = "s" if shapes != 1 else ""
            what = f"envelope + {shapes} shape{plural}" if shapes else "envelope"
            name = result.display_name.replace("result", "run", 1)
            self.run_choice.addItem(f"{name} · {what}", key)
            self.run_choice.setItemData(
                self.run_choice.count() - 1, result.label, Qt.ItemDataRole.ToolTipRole
            )
        if self.run_choice.count() == 0:
            self.run_choice.addItem("No result yet: run the preview", None)
        index = self.run_choice.findData(chosen_run) if chosen_run else -1
        if index < 0:
            # Prefer a current, converged run: that is the one to read values from.
            good = [
                i
                for i in range(self.run_choice.count())
                if (layer := self.layers.get(str(self.run_choice.itemData(i)))) is not None
                and not layer.stale
                and layer.converged
            ]
            index = good[0] if good else 0
        self.run_choice.setCurrentIndex(index)
        self.run_choice.setEnabled(self._result_key() is not None)
        self.run_choice.blockSignals(False)
        self._fill_part_choice()
        self._update_fields()

    def _fill_part_choice(self) -> None:
        """The camera bar's Go-to-part list: the envelope and every shape."""
        self.part_choice.blockSignals(True)
        self.part_choice.clear()
        self.part_choice.addItem("Envelope", "design")
        for key in sorted(k for k in self.layers if k.startswith("shape:")):
            self.part_choice.addItem(key.removeprefix("shape:"), key)
        self.part_choice.blockSignals(False)

    def go_to_part(self, index: int) -> None:
        """Fit the view to a part (its inflated skin when shown, else its design)."""
        key = self.part_choice.itemData(index)
        if not isinstance(key, str):
            return
        inflated = self.sim_key_for(key.removeprefix("shape:"))
        if key.startswith("shape:") and inflated in self.layers and self.layers[inflated].visible:
            key = inflated
        self.zoom_to_layer(key)

    def _field_chosen(self) -> None:
        """The user chose a field: it is kept when the list is filled again (Layer colour
        is the default)."""
        self._layer_colour = self.field_choice.currentData() is None
        self._result_changed()

    def _result_changed(self) -> None:
        self._update_fields()
        self.redraw()

    def _fields_of(self, key: str) -> tuple[dict[str, ResultField], dict[str, str]]:
        """Fields of one part and why others are missing."""
        record = self._records.get(key)
        session = self.controller.session
        layer = self.layers.get(key)
        if record is None or session is None or layer is None:
            return {}, {}
        shape = self._shape_runs.get(key)
        arrays = (
            (shape[0].arrays or session.run_arrays(record.run_id))
            if shape is not None
            else session.run_arrays(record.run_id)
        )
        if arrays is None:
            return {}, dict.fromkeys(FIELD_LABELS, "the run's results are missing")
        if not layer.converged:
            return {}, dict.fromkeys(FIELD_LABELS, "not converged: values are not final")
        if layer.stale:
            return {}, dict.fromkeys(FIELD_LABELS, "stale: the design has changed since this run")
        if shape is not None:
            designed = shape[1]
            return (
                shape_run_fields(arrays, designed.points, designed.triangles),
                shape_missing_fields(arrays),
            )
        model = self._current_model()
        design = session.design if session.design.gores is not None else None
        return (
            run_fields(arrays, model, design),
            missing_fields(arrays, model, record.solver, design),
        )

    def _update_fields(self) -> None:
        """Fields of every part of the chosen run and the Colour-by list (a field no part
        can give is listed but disabled, with the reason as tooltip)."""
        chosen = self.field_choice.currentData()
        self.part_fields, self.part_missing = {}, {}
        for key in self.parts():
            self.part_fields[key], self.part_missing[key] = self._fields_of(key)
        envelope = self._result_key()
        self.fields = self.part_fields.get(envelope or "", {})
        self.missing = self.part_missing.get(envelope or "", {})
        available = {n for fields in self.part_fields.values() for n in fields}
        self.field_choice.blockSignals(True)
        self.field_choice.clear()
        self.field_choice.addItem(LAYER_COLOUR, None)
        items = self.field_choice.model()
        for name, label in FIELD_LABELS.items():
            reason = next(
                (m[name] for m in self.part_missing.values() if name in m),
                None,
            )
            if name not in available and reason is None:
                continue
            if name in DISPLAY_UNITS:  # the list says the unit the scale shows
                label = label.rsplit("[", 1)[0] + f"[{DISPLAY_UNITS[name][1]}]"
            self.field_choice.addItem(label, name)
            i = self.field_choice.count() - 1
            if name not in available:
                self.field_choice.setItemData(i, reason, Qt.ItemDataRole.ToolTipRole)
                if isinstance(items, QStandardItemModel):
                    item = items.item(i)
                    if item is not None:
                        item.setEnabled(False)
        index = self.field_choice.findData(chosen) if chosen in available else -1
        if chosen is None and self._layer_colour:
            index = 0  # Layer colour, as chosen
        if index < 0:
            index = 0  # Layer colour: the default, and when the chosen field is gone
        self.field_choice.setCurrentIndex(max(index, 0))
        self.field_choice.blockSignals(False)
        self._design_for_field()
        self._update_status()

    def _design_for_field(self) -> None:
        """When the field changes, show the design where the colours need it: the
        deviation is drawn on the design surfaces (:meth:`object_layers`)."""
        name = self.field_choice.currentData()
        if name == self._last_field:
            return
        self._last_field = name if isinstance(name, str) else None
        self._apply_state()
        self._fill_list()

    def shown_field(self) -> ResultField | None:
        """The field the chosen run is coloured by (the envelope's, else the first part's
        that has it; None: layer colour)."""
        name = self.field_choice.currentData()
        if not isinstance(name, str):
            return None
        for key in self.parts():
            field = self.part_fields.get(key, {}).get(name)
            if field is not None:
                return field
        return None

    def part_field(self, key: str) -> ResultField | None:
        """The shown field's values on part ``key`` (None: not shown, or not available)."""
        name = self.field_choice.currentData()
        if not isinstance(name, str) or key not in self.parts():
            return None
        return self.part_fields.get(key, {}).get(name)

    def _shared_values(self, name: str) -> np.ndarray:
        """Every part's values of field ``name`` together (for one shared scale)."""
        parts = [
            np.asarray(f[name].values, dtype=np.float64)
            for f in self.part_fields.values()
            if name in f
        ]
        return np.concatenate(parts) if parts else np.zeros(0)

    def _zone_names(self, key: str, run_id: str) -> list[str] | None:
        """Material zone name of each triangle of the envelope solved by run ``run_id``:
        as stored with the run, else from the current solver model (runs saved before
        the names were stored); None without either."""
        session = self.controller.session
        arrays = session.run_arrays(run_id) if session is not None else None
        n = len(self.layers[key].faces)
        if arrays is not None and "tri_zone_name" in arrays and len(arrays["tri_zone_name"]) == n:
            return [str(z) for z in arrays["tri_zone_name"]]
        model = self._current_model()
        if model is None or len(model.tri_zone) != n:
            return None
        return [model.zone_names[int(i)] for i in model.tri_zone]

    def shows_panel_colours(self, key: str, field_chosen: bool | None = None) -> bool:
        """Whether ``key`` is drawn in its panel colours. A solved part of the run is,
        only while no field is chosen (``field_chosen``, default: the Colour-by choice):
        with a field chosen that it cannot give, it is drawn in its plain colour, so the
        panel colours are never read as the field's values. A designed shape, which has
        no fields, always is."""
        layer = self.layers.get(key)
        if field_chosen is None:
            field_chosen = isinstance(self.field_choice.currentData(), str)
        return (
            layer is not None
            and layer.face_colors is not None
            and not layer.stale
            and not (field_chosen and key in self.parts())
        )

    def run_state(self, key: str | None = None) -> RunState | None:
        """Facts about one part of the chosen run (default: its envelope) for the status
        banner (None without a run)."""
        key = key or self._result_key()
        record = self._records.get(key) if key is not None else None
        session = self.controller.session
        if key is None or record is None or session is None:
            return None
        layer = self.layers[key]
        # A shape solved with another run than the chosen one still has its own fields.
        fields = self.part_fields.get(key) or self._fields_of(key)[0]
        failing: list[str] = []
        lows: list[float] = []
        shape = key.startswith("shape-sim:")
        zones = None if shape else self._zone_names(key, record.run_id)
        for name, direction in zip(SAFETY_FIELDS, ("warp", "weft"), strict=True):
            field = fields.get(name)
            if field is None or (zones is None and not shape):
                continue
            zone_of = [f"{self.part_name(key)} skin"] * len(field.values) if shape else zones
            assert zone_of is not None
            failing += failing_zone_names(field.values, zone_of, direction, FOS_LIMIT)
            finite = field.values[np.isfinite(field.values)]
            if finite.size:
                lows.append(float(finite.min()))
        # CalculiX verifies the envelope model only; a special shape's simulation is a
        # preview sub-model and is never shown as verified.
        verified = not shape and any(
            r.solver == "calculix" and r.converged and session.run_status(r) == "current"
            for r in session.project.runs
        )
        return RunState(
            solver=record.solver,
            solver_label=SOLVER_LABELS.get(record.solver, record.solver),
            run_id=record.run_id,
            converged=layer.converged,
            stale=layer.stale,
            status=record.status,
            iterations=record.iterations,
            residual=record.residual,
            errors=tuple(f.message for f in record.findings if f.severity == "error"),
            warnings=tuple(f.message for f in record.findings if "exceed" in f.code),
            failing_zones=tuple(failing),
            min_fos=min(lows) if lows else None,
            limit=FOS_LIMIT,
            limit_source=FOS_LIMIT_SOURCE,
            verified=verified,
        )

    def _update_status(self) -> None:
        """One banner for the chosen run, worst part first and naming it; the run details
        list every part."""
        banners = []
        for key in self.parts():
            banner = banner_for(self.run_state(key))
            if banner is not None:
                banners.append((key, banner))
        if not banners:
            self.banner.clear()
            self._banner_request = ""
        else:
            # The worst status wins; the envelope comes first among equals.
            key, banner = max(banners, key=lambda kb: STATUS_ORDER.index(kb[1].kind))
            title, message = banner.title, banner.message
            if key.startswith("shape-sim:"):
                title = f"{self.part_name(key)}: {title}"
            others = [self.part_name(k) for k, b in banners if k != key and b.kind == banner.kind]
            if others and banner.kind not in ("ok", "info"):
                message += " Also: " + ", ".join(others) + "."
            self.banner.set_status(banner.kind, title, message, banner.action)
            self._banner_request = banner.request
        self._update_details()

    def _update_details(self) -> None:
        """The run details: the envelope run's facts, then one row per part."""
        key = self._result_key()
        record = self._records.get(key) if key is not None else None
        if record is None:
            self.run_details.setText("No solver result for this design yet.")
            return
        sources = ", ".join(
            f"<b>{escape(s)}</b>" if s == "assumed" else escape(s) for s in record.material_sources
        )
        rows = (
            (
                "Solver",
                f"{SOLVER_LABELS.get(record.solver, record.solver)} "
                f"{record.solver_version}".strip(),
            ),
            (
                "Mesh",
                f"{record.n_nodes} nodes, {record.n_elements} elements, "
                f"{record.n_tape_elements} tape elements (envelope)",
            ),
            ("Load case", record.load_case),
            ("Run time", f"{record.run_time:.1f} s (envelope)"),
            ("Volume", f"{record.volume:.1f} m³"),
        )
        body = "".join(f"<tr><td>{escape(k)}&nbsp;</td><td>{escape(v)}</td></tr>" for k, v in rows)
        body += f"<tr><td>Materials&nbsp;</td><td>{sources or '—'}</td></tr>"
        table = "<tr><th align=left>Part</th><th align=left>Status</th><th>Iterations</th>"
        table += "<th>Residual</th><th>Min FoS</th></tr>"
        meshes: list[str] = []
        for part in self.parts():
            r = self._records[part]
            fields = self.part_fields.get(part, {})
            lows = [
                float(np.min(v[np.isfinite(v)]))
                for n in SAFETY_FIELDS
                if n in fields and np.isfinite(v := fields[n].values).any()
            ]
            low = min(lows) if lows else None
            fos = "—" if low is None else f"{low:.2f}" + (" FAIL" if low < FOS_LIMIT else "")
            status = r.status if r.converged else f"{r.status} (NOT converged)"
            if self.layers[part].stale:
                status += ", stale"
            if part != key:
                meshes.append(
                    f"{self.part_name(part)}: {r.n_nodes} nodes, {r.n_elements} elements, "
                    f"{r.run_time:.1f} s"
                )
            table += (
                f"<tr><td>{escape(self.part_name(part))}</td>"
                f"<td>{escape(status)}</td>"
                f"<td align=right>{r.iterations}</td><td align=right>{r.residual:.1e}</td>"
                f"<td align=right>{escape(fos)}</td></tr>"
            )
        notes = "".join(f"<br><small>{escape(m)}</small>" for m in meshes)
        self.run_details.setText(
            f"<table>{body}</table><br><table cellspacing=2>{table}</table>{notes}"
        )
        self.run_details.setToolTip(
            f"Residual: {record.residual_measure}. Special shapes are solved as sub-models "
            "on a patch of the envelope after it (ADR-0031)."
        )

    def _banner_action(self) -> None:
        if self._banner_request:
            self.rerunRequested.emit(self._banner_request)

    def save_screenshot(self, path: str) -> bool:
        """Save the 3D view as an image; False without a renderer."""
        if self.plotter is None:
            return False
        self.plotter.screenshot(path)
        return True

    def _screenshot_clicked(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save 3D view", "", "PNG image (*.png)")
        if path:
            if not path.lower().endswith(".png"):
                path += ".png"
            if not self.save_screenshot(path):
                self.info.setText("No 3D view to save (rendering is not available).")

    # -- rendering ----------------------------------------------------------------------

    def redraw(self) -> None:
        """Draw the visible layers (no-op without a renderer).

        The scene is rebuilt with rendering suppressed and rendered once at the end:
        PyVista renders after every added actor otherwise, which took 22 s for the
        full-size fixture's 473 actors on a software OpenGL renderer (47 ms a frame).
        """
        plotter = self.plotter
        if plotter is None:
            return
        suppressed = plotter.suppress_rendering
        plotter.suppress_rendering = True
        try:
            self._build_scene(plotter)
        finally:
            plotter.suppress_rendering = suppressed
        plotter.render()

    def _build_scene(self, plotter: Any) -> None:
        # Without widgets or a colour scale only the actors whose content changed are
        # touched; otherwise the scene is built from scratch, as after one that had them.
        plain = not (
            self.section.isChecked()
            or self.spline.isChecked()
            or isinstance(self.field_choice.currentData(), str)
        )
        old = self._drawn if plain else None
        if old is None:
            plotter.clear()
            plotter.clear_plane_widgets()
            plotter.clear_spline_widgets()
        drawn: dict[str, tuple[Any, ...]] = {}
        # The camera stays where it is while the scene is only updated.
        camera: dict[str, Any] = {} if old is None else {"reset_camera": False}

        def add(name: str, mesh: Callable[[], Any], content: tuple[Any, ...], **look: Any) -> None:
            """Draw actor ``name``, unless it shows ``content`` in this look already."""
            made_from = (*content, look)
            name = actor_name(name)
            drawn[name] = made_from
            if old is not None and name in plotter.actors and _same(old.get(name), made_from):
                return
            plotter.add_mesh(mesh(), name=name, **look, **camera)

        legend: list[list[str]] = []
        for layer in self.layers.values():
            if layer.visible and layer.polylines:
                for kind, polylines in layer.polylines.items():
                    if not any(len(line) >= 2 for line in polylines):
                        continue
                    # One actor per kind of line: far cheaper to build and to render
                    # than one actor per polyline.
                    add(
                        f"{layer.key}:{kind}",
                        partial(_merged_lines, polylines),
                        (polylines,),
                        color=RIGGING_COLORS.get(kind, layer.color),
                        line_width=LINE_WIDTHS.get(kind, 2),
                    )
                if len(layer.faces) == 0:
                    legend.append([layer.legend_name, layer.color])
            if not layer.visible or len(layer.faces) == 0:
                continue
            surface = partial(_surface_mesh, layer.points, layer.faces)
            mode = self.display_mode.currentText()
            wire = layer.kind == "rest" or mode == "Wireframe"
            style = "wireframe" if wire else "surface"
            with_edges = mode == "Shaded + mesh edges"
            opacity = 0.35 if layer.kind == "reference" else 1.0
            deviation = self._design_deviation(layer)
            if deviation is not None:
                # The deviation from the design is drawn on the design surface itself.
                mesh = surface()
                plotter.add_mesh(
                    mesh,
                    name=actor_name(layer.key),
                    show_edges=with_edges,
                    style=style,
                    **self._deviation_kwargs(mesh, deviation),
                )
                legend.append([layer.legend_name, layer.color])
                continue
            if self.shows_panel_colours(layer.key) and layer.face_colors is not None:
                rgb_kwargs: dict[str, Any] = {"show_edges": with_edges}
                if not layer.converged:
                    # Never drawn like a normal result: red mesh edges over its colours.
                    rgb_kwargs = {"show_edges": True, "edge_color": "#b42318"}
                add(
                    layer.key,
                    partial(_surface_mesh, layer.points, layer.faces, layer.face_colors),
                    (layer.points, layer.faces, layer.face_colors),
                    scalars="rgb",
                    rgb=True,
                    style=style,
                    **rgb_kwargs,
                )
                legend.append([layer.legend_name, layer.color])
                continue
            colour_by = self.part_field(layer.key)
            if (
                colour_by is not None
                and colour_by.name in DIVERGING_FIELDS
                and self._on_design(layer.key)
            ):
                # The design surface carries the colours: the result is a faint outline.
                colour_by = None
                style, opacity = "wireframe", 0.25
            kwargs: dict[str, Any]
            mesh = None
            if colour_by is not None and not layer.stale and layer.converged:
                mesh = surface()
                kwargs = self._field_kwargs(mesh, colour_by)
            else:
                kwargs = {"color": layer.color}
            kwargs.update(style=style, opacity=opacity)
            if colour_by is not None and "scalars" in kwargs:
                kwargs["show_edges"] = with_edges  # edges would hide the colours
            if not layer.converged:
                # Never drawn like a normal result: red mesh edges over the layer colour.
                kwargs.update(show_edges=True, edge_color="#b42318")
            if self.section.isChecked() and layer.kind != "design":
                plotter.add_mesh_clip_plane(surface() if mesh is None else mesh, **kwargs)
            else:
                kwargs.setdefault("show_edges", with_edges or layer.kind not in SMOOTH_KINDS)
                if mesh is not None:
                    plotter.add_mesh(mesh, name=actor_name(layer.key), **kwargs)
                else:
                    add(layer.key, surface, (layer.points, layer.faces), **kwargs)
            if layer.tapes:
                # Every tape in one line actor (one actor per tape was 462 actors on the
                # full-size fixture, each a draw call in every frame).
                edges = np.vstack([np.asarray(e).reshape(-1, 2) for e in layer.tapes.values()])
                add(
                    f"{layer.key}:tapes",
                    partial(_edge_mesh, layer.points, edges),
                    (layer.points, edges),
                    color="#d62728",
                    line_width=3,
                )
            legend.append([layer.legend_name, layer.color])
        if old is not None:
            for name in old.keys() - drawn.keys():
                plotter.remove_actor(name)
        if old is not None and _same(old.get(LEGEND), (legend,)):
            pass  # shown already
        elif not legend and old is not None:
            plotter.remove_legend()
        elif legend:
            if old is not None:
                plotter.remove_legend()
            # Lower left: the view cube is top right and the colour scale on the right.
            # VTK scales the text to fill the box: keep it small for the short names.
            height = min(0.04 * len(legend), 0.2)
            plotter.add_legend(legend, bcolor="white", size=(0.22, height), loc="lower left")
        if (
            self.spline.isChecked()
            and self.controller.design is not None
            and self.controller.design.gores is not None
        ):
            r, z = control_arrays(self.controller.design)
            pts = np.column_stack([r, np.zeros_like(r), z])
            plotter.add_spline_widget(
                self._spline_changed,
                initial_points=pts,
                n_handles=len(pts),
                resolution=200,
                interaction_event="end",
            )
        drawn[LEGEND] = (legend,)
        self._drawn = drawn if plain else None
        self._add_selection_actor(plotter)
        self._add_hint_actor(plotter)

    # -- the selection ------------------------------------------------------------------

    def _selection_bar(self) -> QHBoxLayout:
        """The selection row: what is selected, Face selection, the nudge arrows and
        step for a selected special shape, and Symmetry axis… (as the Special shapes'
        On the balloon tab)."""
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(QLabel("Selected:"))
        self.selection_label = QLabel("-")
        self.selection_label.setObjectName("selectionLabel")
        row.addWidget(self.selection_label)
        face = QPushButton("Face selection")
        face.setObjectName("face_selection")
        face.setToolTip(
            "Look straight at the selected element (a special shape, panel row, control "
            "point or rigging component; highlighted in magenta). The view turns to a new "
            "selection by itself."
        )
        face.clicked.connect(lambda: self.face_selection(force=True))
        self.view_buttons["face_selection"] = face
        row.addWidget(face)
        row.addSpacing(12)
        row.addWidget(QLabel("Nudge shape:"))
        self.nudge_buttons: dict[str, QPushButton] = {}
        for key, (text, tip, d) in {
            "left": ("◀", "Round the envelope, towards lower gores", (-1.0, 0.0)),
            "right": ("▶", "Round the envelope, towards higher gores", (1.0, 0.0)),
            "up": ("▲", "Up the tape, towards the crown", (0.0, 1.0)),
            "down": ("▼", "Down the tape, towards the mouth", (0.0, -1.0)),
        }.items():
            button = QPushButton(text)
            button.setObjectName(f"view3d_nudge_{key}")
            button.setToolTip(f"Nudge the selected special shape: {tip.lower()}")
            button.setAutoRepeat(True)
            button.setMaximumWidth(32)
            button.clicked.connect(lambda _c=False, d=d: self.nudge(*d))
            self.nudge_buttons[key] = button
            row.addWidget(button)
        self.nudge_step = QComboBox()
        self.nudge_step.setObjectName("view3dNudgeStep")
        for mm in NUDGE_STEPS_MM:
            self.nudge_step.addItem(f"{mm} mm", mm / 1000.0)
        self.nudge_step.setCurrentIndex(2)
        row.addWidget(self.nudge_step)
        row.addSpacing(12)
        axis = QPushButton("Symmetry axis…")
        axis.setObjectName("view3d_axis")
        axis.setToolTip(
            "Place a symmetry axis, seeing it and the mirror images it would make as you "
            "point (opens the Special shapes mode's On the balloon tab)"
        )
        axis.clicked.connect(self.axisRequested)
        row.addWidget(axis)
        row.addStretch(1)
        return row

    def selected_shape(self) -> str | None:
        """The special shape selected (from the workspace selection), or None."""
        sel = self.controller.selection
        return sel.removeprefix("shape:") if sel.startswith("shape:") else None

    def nudge(self, d_hoop: float, d_tape: float) -> None:
        """Nudge the selected special shape by the step (Shift held: five steps)."""
        if self.selected_shape() is None:
            return
        step = float(self.nudge_step.currentData())
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            step *= 5.0
        self.nudged.emit(d_hoop * step, d_tape * step)

    def selection_highlight(self) -> Any:
        """The selection as drawn on the balloon (:class:`~envelopelab.project.highlight.
        Highlight`): a special shape's footprint, or the element's lines; None for
        nothing to show."""
        from envelopelab.project.highlight import Highlight, selection_highlight

        c = self.controller
        design = c.design
        provider = c.placement_provider
        if design is None or design.gores is None:
            return None
        sel = c.selection
        name = self.selected_shape()
        if name is not None:
            data = provider() if provider is not None else None
            shape = None if data is None else next((s for s in data.shapes if s.name == name), None)
            if shape is None:
                return None
            loop = shape.footprint3d
            lines = [] if loop is None else [np.vstack([loop, loop[:1]])]
            return Highlight(f"special shape {name}", lines, shape.base3d, sel)
        try:
            rows = c.rows()
        except ValueError:
            rows = []
        return selection_highlight(design, sel, rows=rows, rigging=c.rigging_polylines())

    def show_selection(self) -> None:
        """Highlight the selection and, when it is new, turn to face it."""
        self._highlight = self.selection_highlight()
        h = self._highlight
        self.selection_label.setText("-" if h is None else h.label)
        for button in self.nudge_buttons.values():
            button.setEnabled(self.selected_shape() is not None)
        if self.plotter is None:
            return
        self._add_selection_actor(self.plotter)
        self.face_selection()
        self.plotter.render()

    def _add_selection_actor(self, plotter: Any) -> None:
        h = self._highlight
        if h is None or not h.lines:
            plotter.remove_actor("selection-highlight")
            return
        plotter.add_mesh(
            _merged_lines(h.lines),
            color=SELECTION_COLOR,
            line_width=5,
            name="selection-highlight",
            pickable=False,
            reset_camera=False,
        )

    def show_hint(self) -> None:
        """Draw where the value pointed at or edited acts (amber); a focused value's hint
        also turns the view to face it."""
        if self.plotter is None or (not self.isVisible() and self.controller.defer_hidden):
            return
        self._add_hint_actor(self.plotter)
        h = self.controller.hint_highlight()
        if self.controller.hint_focused and h is not None and h.focus is not None:
            x, y = float(h.focus[0]), float(h.focus[1])
            if math.hypot(x, y) > 1e-6 and h.key != self._faced:
                self._faced = h.key
                azimuth = math.atan2(y, x)
                self._apply_pose(facing(tuple(self.plotter.bounds), azimuth, self._view_angle()))
        self.plotter.render()

    def _add_hint_actor(self, plotter: Any) -> None:
        h = self.controller.hint_highlight()
        if h is None or not h.lines:
            plotter.remove_actor("hint-highlight")
            return
        plotter.add_mesh(
            _merged_lines(h.lines),
            color=HINT_COLOR,
            line_width=4,
            name="hint-highlight",
            pickable=False,
            reset_camera=False,
        )

    def face_selection(self, force: bool = False) -> None:
        """Look straight at the selected element (only when it changed, unless
        ``force``); mouth down, the azimuth of its focus point."""
        h = self._highlight
        if self.plotter is None or h is None or h.focus is None:
            return
        if not force and h.key == self._faced:
            return
        self._faced = h.key
        x, y = float(h.focus[0]), float(h.focus[1])
        if math.hypot(x, y) < 1e-6:
            return  # on the axis: every side faces it
        azimuth = math.atan2(y, x)
        self._apply_pose(facing(tuple(self.plotter.bounds), azimuth, self._view_angle()))

    def _field_kwargs(self, mesh: Any, field: ResultField) -> dict[str, Any]:
        """``add_mesh`` arguments that colour ``mesh`` by ``field``, with its scalar bar.

        Factors of safety and the wrinkle state are drawn in bands (values below the limit
        always in the fail colour); other fields on a continuous colour map, in the units
        of :data:`DISPLAY_UNITS`.
        """
        scale, unit = DISPLAY_UNITS.get(field.name, (1.0, field.unit))
        title = SHORT_TITLES[field.name] + (f" [{unit}]" if unit != "-" else "")
        data = mesh.cell_data if field.location == "triangle" else mesh.point_data
        bands: Bands | None = None
        if field.name in SAFETY_FIELDS:
            bands = fos_bands(field.values, FOS_LIMIT)
            title += f"\nlimit {FOS_LIMIT:g} ({FOS_LIMIT_SOURCE})"
        elif field.name == "wrinkle_state":
            bands = wrinkle_bands(field.values)
        bar = {
            "title": title,
            "vertical": True,
            "position_x": 0.84,
            "position_y": 0.08,
            "height": 0.5,
            "width": 0.06,
            "title_font_size": 14,
            "label_font_size": 12,
        }
        if bands is not None:
            n = len(bands.colors)
            data["field"] = bands.index.astype(np.float64)
            return {
                "scalars": "field",
                "cmap": list(bands.colors),
                "clim": (-0.5, n - 0.5),
                "n_colors": n,
                "annotations": {float(i): text for i, text in enumerate(bands.labels)},
                "scalar_bar_args": {**bar, "n_labels": 0},
            }
        data["field"] = np.asarray(field.values, dtype=np.float64) * scale
        if field.name in DIVERGING_FIELDS:
            return self._deviation_kwargs(mesh, np.asarray(field.values), data=data)
        # One scale for every part of the run (the envelope and its shapes).
        shared = self._shared_values(field.name) * scale
        finite = shared[np.isfinite(shared)]
        clim = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
        if clim[1] <= clim[0]:
            clim = (clim[0], clim[0] + 1.0)
        return {
            "scalars": "field",
            "cmap": CONTINUOUS_CMAP,
            "clim": clim,
            "scalar_bar_args": {**bar, "fmt": "%.3g"},
        }

    @staticmethod
    def _design_key(part: str) -> str:
        """The layer of a part's design: the envelope's design surface, or a special
        shape's designed skin."""
        if part.startswith("shape-sim:"):
            return "shape:" + shape_name(part)
        return "design"

    def _on_design(self, part: str) -> bool:
        """A part's deviation is drawn on its design (shown and current)."""
        design = self.layers.get(self._design_key(part))
        return design is not None and design.visible and not design.stale

    def _design_deviation(self, layer: Layer) -> np.ndarray | None:
        """Deviation (m) at a design layer's points when the chosen run is coloured by
        the deviation and ``layer`` is one of its parts' design, else None. Interpolated
        linearly from that part's nodes (where the deviation is exact) for display."""
        for part in self.parts():
            field = self.part_field(part)
            if (
                self._design_key(part) != layer.key
                or field is None
                or field.name not in DIVERGING_FIELDS
                or not self._on_design(part)
            ):
                continue
            result = self.layers[part]
            cache_key = (part, self.controller.revision, len(layer.points))
            cached = self._deviation_cache.get(layer.key)
            if cached is None or cached[0] != cache_key:
                values = interpolate_on_mesh(
                    layer.points, result.points, result.faces, field.values
                )
                self._deviation_cache[layer.key] = (cache_key, values)
            return self._deviation_cache[layer.key][1]
        return None

    def _deviation_kwargs(self, mesh: Any, values: np.ndarray, data: Any = None) -> dict[str, Any]:
        """``add_mesh`` arguments for a deviation (m, per point): diverging colours
        symmetric about zero, in mm, red outside the design and blue inside."""
        mm = np.asarray(values, dtype=np.float64) * 1000.0
        (mesh.point_data if data is None else data)["field"] = mm
        # The scale comes from the exact values at the result's nodes, so interpolating
        # onto the design surface never hides the largest deviation.
        exact = self._shared_values("deviation") * 1000.0
        if not exact.size:
            exact = mm
        finite = exact[np.isfinite(exact)]
        limit = max(float(np.abs(finite).max()), 1.0) if finite.size else 1.0
        title = "Deviation [mm]\n+ outside, - inside"
        return {
            "scalars": "field",
            "cmap": DIVERGING_CMAP,
            "clim": (-limit, limit),
            "nan_color": "#c7c7c7",
            "scalar_bar_args": {
                "title": title,
                "vertical": True,
                "position_x": 0.84,
                "position_y": 0.08,
                "height": 0.5,
                "width": 0.06,
                "title_font_size": 14,
                "label_font_size": 12,
                "fmt": "%.0f",
            },
        }

    def _spline_changed(self, polyline: object) -> None:
        handles = self.spline_widgets()
        if not handles:
            return
        widget = handles[0]
        pts = np.array([widget.GetHandlePosition(i) for i in range(widget.GetNumberOfHandles())])
        points = [(float(math.hypot(p[0], p[1])), float(p[2])) for p in pts]
        self.controller.edit("set_control_points", points, "Edit profile in the 3D view")

    def spline_widgets(self) -> list[Any]:
        """The active VTK spline widgets (empty without a renderer)."""
        plotter = self.plotter
        if plotter is None:
            return []
        widgets = getattr(plotter, "widgets", None)  # PyVista >= 0.47
        found = getattr(widgets, "spline_widgets", None) if widgets is not None else None
        if found is None:
            found = getattr(plotter, "spline_widgets", [])
        return list(found)

    def _toggle_pick(self, on: bool) -> None:
        plotter = self.plotter
        if on:
            # Picking replaces the mouse handling that dragging relies on.
            self.drag_shapes.setChecked(False)
        if plotter is None:
            return
        if on:
            plotter.enable_cell_picking(callback=self._picked, through=False, show_message=False)
        else:
            plotter.disable_picking()
        if self.turntable is not None:
            self.turntable.attach()  # picking replaces the interactor style

    def part_at(self, point: np.ndarray) -> str | None:
        """The part of the chosen run whose surface ``point`` (m) lies on (the nearest),
        or None without parts."""
        best: tuple[float, str] | None = None
        for key in self.parts():
            pts = self.layers[key].points
            if len(pts) == 0:
                continue
            d = float(np.min(np.linalg.norm(np.asarray(pts) - point, axis=1)))
            if best is None or d < best[0]:
                best = (d, key)
        return None if best is None else best[1]

    def probe_text(self, part: str | None, tri: int) -> str:
        """What the Probe shows for element ``tri`` of a part (the envelope when None)."""
        rest = self.layers.get("rest")
        if part is None or not part.startswith("shape-sim:"):
            zone = rest.zones[tri] if rest is not None and tri < len(rest.zones) else "?"
            text = f"Envelope · element {tri}: material zone {zone}"
            fields = self.part_fields.get(part or "", self.fields)
        else:
            text = f"{self.part_name(part)} skin · element {tri}"
            fields = self.part_fields.get(part, {})
        for name, shown_field in fields.items():
            if shown_field.location == "triangle" and tri < len(shown_field.values):
                scale, unit = DISPLAY_UNITS.get(name, (1.0, shown_field.unit))
                value = float(shown_field.values[tri]) * scale
                label = FIELD_LABELS[name].rsplit(" [", 1)[0]
                shown = "unloaded" if math.isinf(value) else f"{value:.3g} {unit}".rstrip(" -")
                if name in SAFETY_FIELDS and value < FOS_LIMIT:
                    shown += f" — BELOW LIMIT {FOS_LIMIT:g}"
                text += f"\n{label}: {shown}"
        return text

    def _picked(self, cell: object) -> None:
        if cell is None:
            return
        ids = getattr(cell, "cell_data", {}).get("vtkOriginalCellIds")
        if ids is None or len(ids) == 0:
            return
        points = getattr(cell, "points", None)
        part = (
            self.part_at(np.asarray(points, dtype=float).mean(axis=0))
            if points is not None and len(points)
            else None
        )
        self.info.setText(self.probe_text(part, int(ids[0])))

    # -- dragging special shapes -------------------------------------------------------

    def begin_shape_drag(self, name: str) -> bool:
        """Start dragging special shape ``name``; False for an unknown shape."""
        session = self.controller.session
        spec = (
            None
            if session is None
            else next((s for s in session.state.shapes if s.name == name), None)
        )
        if spec is None or self.controller.envelope_surface() is None:
            return False
        self.drag = ShapeDrag(name, spec.placement, spec.placement)
        if self.controller.selection != f"shape:{name}":
            # The nudge arrows move it next; it is in view already, so the camera stays.
            self._faced = f"shape:{name}"
            self.controller.select(f"shape:{name}")
        self.info.setText(f"Moving {name}: drag over the envelope and release to place it")
        return True

    def drag_shape_to(self, point: np.ndarray) -> ShapePlacement | None:
        """Move the dragged shape's preview to the envelope point nearest ``point`` (m)."""
        drag, surface = self.drag, self.controller.envelope_surface()
        session = self.controller.session
        if drag is None or surface is None or session is None:
            return None
        spec = next((s for s in session.state.shapes if s.name == drag.name), None)
        if spec is None:
            self.cancel_shape_drag()
            return None
        drag.placement = placement_at(surface, point, drag.placement)
        drag.outline = footprint_preview(surface, drag.placement, base_radius(spec))
        p = drag.placement
        where = self.controller.describe_position(p.gore, p.across, p.tape_position)
        self.info.setText(f"Moving {drag.name}: {where}; release to place it")
        self._draw_drag(self.controller.drag_motions(drag.name, p))
        return drag.placement

    def end_shape_drag(self) -> bool:
        """Place the dragged shape where its preview is (one undo step); True if it moved."""
        drag, self.drag = self.drag, None
        if drag is None:
            self._end_drag_drawing()
            return False
        p, s = drag.placement, drag.start
        if (p.gore, p.tape_position, p.across) == (s.gore, s.tape_position, s.across):
            self._end_drag_drawing()
            self.info.setText("")
            return False
        # Not rendered before the move, which draws the shapes at the new place at once.
        self._end_drag_drawing(render=False)
        moved = self.controller.place_shape(drag.name, p)
        if self.plotter is not None:
            self.plotter.render()
        where = self.controller.describe_position(p.gore, p.across, p.tape_position)
        self.info.setText(
            f"Moved {drag.name} to {where}; it is being placed (see Special shapes)"
            if moved
            else ""
        )
        return moved

    def cancel_shape_drag(self) -> None:
        """Stop dragging without moving the shape."""
        self.drag = None
        self._end_drag_drawing()
        self.info.setText("")

    def _draw_drag(self, motions: dict[str, np.ndarray]) -> None:
        """Draw the dragged shape (and the shapes mirrored with it) moved by ``motions``,
        and its footprint at the new place, in one frame."""
        plotter, drag = self.plotter, self.drag
        if plotter is None or drag is None or drag.outline is None:
            return
        import pyvista as pv

        pose_shapes(plotter, motions)
        plotter.add_mesh(
            pv.lines_from_points(drag.outline),
            color=DRAG_COLOR,
            line_width=4,
            name=DRAG_ACTOR,
            pickable=False,
            reset_camera=False,
            render=False,
        )
        plotter.render()

    def _end_drag_drawing(self, render: bool = True) -> None:
        """Remove the drag's outline and put the shapes back where they are drawn."""
        plotter = self.plotter
        if plotter is None or DRAG_ACTOR not in plotter.actors:
            return
        plotter.remove_actor(DRAG_ACTOR, render=False)
        reset_shape_poses(plotter)
        if render:
            plotter.render()

    def _toggle_drag(self, on: bool) -> None:
        if on:
            self.pick.setChecked(False)
        turntable = self.turntable
        if turntable is not None:
            # A press on a special shape drags it; elsewhere the camera turns as usual.
            turntable.press_hook = self._drag_press if on else None
            turntable.move_hook = self._drag_move if on else None
            turntable.release_hook = self.end_shape_drag if on else None
        if not on:
            self.cancel_shape_drag()

    def _pick(self, keys: list[str]) -> tuple[str, np.ndarray] | None:
        """Layer key and point (m) under the mouse among the actors of ``keys``."""
        plotter = self.plotter
        if plotter is None:
            return None
        from vtkmodules.vtkRenderingCore import vtkCellPicker

        actors = {k: plotter.actors[n] for k in keys if (n := actor_name(k)) in plotter.actors}
        if not actors:
            return None
        if self._picker is None:
            self._picker = vtkCellPicker()
            self._picker.SetTolerance(0.0005)
            self._picker.PickFromListOn()
        picker = self._picker
        picker.InitializePickList()
        for actor in actors.values():
            picker.AddPickList(actor)
        x, y = plotter.iren.interactor.GetEventPosition()
        if not picker.Pick(x, y, 0, plotter.renderer):
            return None
        hit = picker.GetActor()
        key = next((k for k, a in actors.items() if a is hit), None)
        return None if key is None else (key, np.array(picker.GetPickPosition()))

    def _shape_keys(self) -> list[str]:
        return [k for k, layer in self.layers.items() if layer.kind == "shape" and layer.visible]

    def _drag_press(self) -> bool:
        """Start dragging the special shape under the mouse; False when the press misses
        every shape (the camera then turns)."""
        # The design surface is in the pick list so a shape hidden behind it is not hit.
        hit = self._pick([*self._shape_keys(), "design"])
        if hit is None or not hit[0].startswith("shape:"):
            return False
        return self.begin_shape_drag(hit[0].removeprefix("shape:"))

    def _drag_move(self) -> None:
        if self.drag is None:
            return
        hit = self._pick(["design"])
        if hit is not None:
            self.drag_shape_to(hit[1])

    def _reset_camera(self) -> None:
        if self.plotter is not None:
            self.plotter.reset_camera()

    # -- viewpoints ---------------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt API)
        """View keys pressed over the render widget choose views (VTK never sees them)."""
        if watched is self.plotter and event.type() in (
            QEvent.Type.KeyPress,
            QEvent.Type.ShortcutOverride,
        ):
            assert isinstance(event, QKeyEvent)
            # A keypad digit is the same view key as the number-row digit.
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            combination = QKeyCombination(modifiers, Qt.Key(event.key()))
            sequence = QKeySequence(combination).toString()
            action = self.view_keys.get(sequence)
            if action is not None:
                if event.type() == QEvent.Type.KeyPress:
                    action()
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def _apply_pose(self, pose: CameraPose) -> None:
        plotter = self.plotter
        camera = plotter.camera
        camera.position = tuple(pose.position)
        camera.focal_point = tuple(pose.focal_point)
        camera.up = tuple(pose.view_up)
        camera.parallel_scale = pose.parallel_scale
        plotter.reset_camera_clipping_range()
        plotter.render()

    def _pose(self) -> CameraPose:
        camera = self.plotter.camera
        return CameraPose(
            np.array(camera.position, dtype=float),
            np.array(camera.focal_point, dtype=float),
            np.array(camera.up, dtype=float),
            float(camera.parallel_scale),
        )

    def set_view(self, key: str) -> None:
        """Look at the whole visible scene from a standard view (:data:`VIEWS`), or fit
        the current view to it (``"fit"``)."""
        plotter = self.plotter
        if plotter is None:
            return
        if key == "fit":
            plotter.reset_camera()
            plotter.render()
            return
        angle = float(plotter.camera.view_angle)
        self._apply_pose(view_pose(tuple(plotter.bounds), key, angle))

    def turn_gores(self, gores: int) -> None:
        """Turn the view about the envelope axis by ``gores`` gores (counter-clockwise
        seen from above for a positive count)."""
        if self.plotter is None:
            return
        design = self.controller.design
        count = design.gores.count if design is not None and design.gores is not None else 12
        self._apply_pose(turn_about_axis(self._pose(), gores * gore_step(count)))

    def face_seam(self, seam: int) -> None:
        """Look straight at vertical seam ``seam`` (1..N), mouth down."""
        if self.plotter is None:
            return
        count = self._gore_count()
        azimuth = seam_azimuth(min(max(seam, 1), count), count)
        self._apply_pose(facing(tuple(self.plotter.bounds), azimuth, self._view_angle()))

    def face_gore(self, gore: int) -> None:
        """Look straight at the centre of gore ``gore`` (1..N), mouth down."""
        if self.plotter is None:
            return
        count = self._gore_count()
        azimuth = gore_centre_azimuth(min(max(gore, 1), count), count)
        self._apply_pose(facing(tuple(self.plotter.bounds), azimuth, self._view_angle()))

    def zoom_to_layer(self, key: str | None) -> None:
        """Fit the view to one layer, keeping the viewing direction."""
        layer = self.layers.get(key) if key is not None else None
        if self.plotter is None or layer is None:
            return
        parts = [np.asarray(layer.points, dtype=float).reshape(-1, 3)]
        for lines in layer.polylines.values():
            parts += [np.asarray(line, dtype=float).reshape(-1, 3) for line in lines]
        points = np.vstack([p for p in parts if len(p)]) if any(len(p) for p in parts) else None
        if points is None:
            return
        lo, hi = points.min(axis=0), points.max(axis=0)
        bounds = (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])
        self._apply_pose(fit_to_bounds(self._pose(), bounds, self._view_angle()))

    def _selected_layer(self) -> str | None:
        item = self.layer_list.currentItem()
        key = None if item is None else item.data(0, Qt.ItemDataRole.UserRole)
        return key if isinstance(key, str) else None

    def _gore_count(self) -> int:
        design = self.controller.design
        return design.gores.count if design is not None and design.gores is not None else 12

    def _view_angle(self) -> float:
        return float(self.plotter.camera.view_angle)

    # -- saved viewpoints ---------------------------------------------------------------

    def _views_key(self) -> str:
        session = self.controller.session
        path = None if session is None else session.path
        return "view3d/saved/" + (str(path.resolve()) if path is not None else "unsaved")

    def saved(self) -> list[dict[str, object]]:
        """Saved viewpoints of this project, oldest first (``name`` and the camera)."""
        key = self._views_key()
        if self.settings is None:
            return list(self._session_views.get(key, []))
        raw = self.settings.value(key)
        try:
            views = json.loads(str(raw)) if raw else []
        except json.JSONDecodeError:
            views = []
        return [v for v in views if isinstance(v, dict) and "name" in v]

    def _store(self, views: list[dict[str, object]]) -> None:
        key = self._views_key()
        if self.settings is None:
            self._session_views[key] = views
        else:
            self.settings.setValue(key, json.dumps(views))
            self.settings.sync()
        self._fill_saved()

    def _fill_saved(self) -> None:
        self.saved_views.blockSignals(True)
        self.saved_views.clear()
        for view in self.saved():
            self.saved_views.addItem(str(view["name"]))
        self.saved_views.blockSignals(False)

    def save_view(self, name: str) -> bool:
        """Remember the current viewpoint as ``name`` (replacing one of that name)."""
        name = name.strip()
        if self.plotter is None or not name:
            return False
        entry = {"name": name, **pose_to_dict(self._pose(), self.orthographic.isChecked())}
        views = [v for v in self.saved() if v.get("name") != name] + [entry]
        self._store(views)
        self.saved_views.setCurrentText(name)
        return True

    def restore_view(self, name: str) -> bool:
        """Go to the saved viewpoint ``name``."""
        if self.plotter is None:
            return False
        for view in self.saved():
            if view.get("name") == name:
                try:
                    pose, parallel = pose_from_dict(view)
                except ValueError:
                    return False
                self.orthographic.setChecked(parallel)
                self._apply_pose(pose)
                return True
        return False

    def delete_view(self, name: str) -> bool:
        """Forget the saved viewpoint ``name``."""
        views = self.saved()
        kept = [v for v in views if v.get("name") != name]
        if len(kept) == len(views):
            return False
        self._store(kept)
        return True

    def _save_view_clicked(self) -> None:
        default = f"View {len(self.saved()) + 1}"
        if not self.controller.defer_hidden:  # scripted window: no dialog
            self.save_view(default)
            return
        name, ok = QInputDialog.getText(self, "Save view", "Name of this viewpoint:", text=default)
        if ok:
            self.save_view(name)

    def _set_projection(self, parallel: bool) -> None:
        plotter = self.plotter
        if plotter is None:
            return
        if parallel:
            plotter.enable_parallel_projection()
        else:
            plotter.disable_parallel_projection()
        plotter.render()

    def close_renderer(self) -> None:
        """Release the VTK render window."""
        if self.turntable is not None:
            self.turntable.close()
            self.turntable = None
        if self.plotter is not None:
            self.plotter.close()
            self.plotter = None
