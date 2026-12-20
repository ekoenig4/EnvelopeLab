"""Dialog choosing a basic shape and its sizes for a revolved profile (ADR-0078): a whole
profile, a top from the selected anchor to the axis, or the shape of one span. It only
collects the choice; :mod:`envelopelab.project.shape_profile` makes the curve."""

from __future__ import annotations

from typing import Literal

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QWidget,
)

from envelopelab.project.shape_profile import PROFILE_SHAPES, TOP_SHAPES

Mode = Literal["profile", "top", "span"]
#: Which sizes each shape takes (the others are greyed out).
FIELDS: dict[str, tuple[str, ...]] = {
    "circle": ("width", "opening"),
    "ellipse": ("width", "height", "opening"),
    "triangle": ("width", "height"),
    "rectangle": ("width", "height"),
    "teardrop": ("width", "height", "opening"),
    "ball": ("width",),
    "cone": ("height",),
    "flat": (),
    "line": (),
    "arc": ("radius", "outward"),
}
SPAN_SHAPES = {"line": "Straight line", "arc": "Arc of a circle"}


class ProfileShapeDialog(QDialog):
    """See module docstring. ``mode``: ``profile`` (the whole profile), ``top`` (from the
    selected anchor to the axis) or ``span`` (between two neighbouring anchors);
    ``defaults``: starting sizes, m."""

    def __init__(
        self, parent: QWidget | None, mode: Mode, defaults: dict[str, float] | None = None
    ) -> None:
        super().__init__(parent)
        self.mode = mode
        self.setObjectName("profileShapeDialog")
        titles = {
            "profile": "New profile from a shape",
            "top": "Shape the top (from the selected anchor to the axis)",
            "span": "Shape the selected span",
        }
        self.setWindowTitle(titles[mode])
        d = defaults or {}
        self.shape = QComboBox()
        self.shape.setObjectName("profileShapeKind")
        names = {"profile": PROFILE_SHAPES, "top": TOP_SHAPES, "span": SPAN_SHAPES}[mode]
        for key, label in names.items():
            self.shape.addItem(label, key)
        if mode == "top":
            self.shape.setItemText(
                self.shape.findData("ellipse"), "Ellipsoid (height above the anchor)"
            )
        self.width_box = self._metres("profileShapeWidth", d.get("width", 1.0))
        self.height_box = self._metres("profileShapeHeight", d.get("height", 1.0))
        self.opening_box = self._metres("profileShapeOpening", d.get("opening", 0.5))
        self.radius_box = self._metres("profileShapeRadius", d.get("radius", 1.0))
        self.outward = QCheckBox("Bulge away from the axis")
        self.outward.setObjectName("profileShapeOutward")
        self.outward.setChecked(True)
        form = QFormLayout(self)
        form.addRow("Shape", self.shape)
        self._labels = {
            "width": QLabel("Width (diameter, m)"),
            "height": QLabel("Height (m)"),
            "opening": QLabel("Opening diameter at the base (m)"),
            "radius": QLabel("Arc radius (m)"),
        }
        for key, box in (
            ("width", self.width_box),
            ("height", self.height_box),
            ("opening", self.opening_box),
            ("radius", self.radius_box),
        ):
            form.addRow(self._labels[key], box)
        form.addRow(self.outward)
        note = QLabel("The shape becomes ordinary anchors you can keep editing (one undo step).")
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        form.addRow(note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.shape.currentIndexChanged.connect(self._enable)
        self._enable()

    @staticmethod
    def _metres(name: str, value: float) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setObjectName(name)
        box.setRange(0.001, 1000.0)
        box.setDecimals(3)
        box.setSingleStep(0.05)
        box.setValue(max(value, 0.001))
        box.setSuffix(" m")
        return box

    def kind(self) -> str:
        """The shape chosen (a key of the shape tables)."""
        return str(self.shape.currentData())

    def _enable(self) -> None:
        used = FIELDS.get(self.kind(), ())
        for key, box in (
            ("width", self.width_box),
            ("height", self.height_box),
            ("opening", self.opening_box),
            ("radius", self.radius_box),
        ):
            box.setEnabled(key in used)
            self._labels[key].setEnabled(key in used)
        self.outward.setEnabled("outward" in used)
        if self.mode == "top" and self.kind() == "ellipse":
            self._labels["height"].setText("Height above the anchor (m)")
        elif self.mode == "top":
            self._labels["height"].setText("Height of the point above the anchor (m)")
        else:
            self._labels["height"].setText("Height (m)")

    def values(self) -> dict[str, float | bool | str]:
        """The choice: ``kind`` and the sizes it takes (m), ``outward`` for an arc."""
        return {
            "kind": self.kind(),
            "width": self.width_box.value(),
            "height": self.height_box.value(),
            "opening": self.opening_box.value(),
            "radius": self.radius_box.value(),
            "outward": self.outward.isChecked(),
        }
