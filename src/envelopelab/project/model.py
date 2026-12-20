"""Project file: a design document with its pattern annotations, history and run records.

An EnvelopeLab *project* (``*.elproj``, format ``envelopelab.project`` version 2) is a
JSON file that wraps one design document (unchanged, in the design schema) with

* **pattern annotations** per panel row (printed label, grain direction, fabric zone,
  seam allowance override, notches, tape paths, feature locations, and an optional
  *manual override* of the finished outline);
* **named snapshots** and **design versions** (full copies of the design state);
* a **provenance log** (append-only record of flagged edits such as manual overrides);
* **run records** of preview and CalculiX solves (solver, convergence, residual, run time,
  mesh size, material sources, load case, design hash and the input fingerprint that
  decides whether the result is still current). Result arrays are kept next to the
  project in ``<name>.elproj.runs/<run_id>.npz``.
* **constraint locks** of the standard-gore editor, and the **profile target** (the
  intended inflated tape line) while the profile is compensated for the solved shape;
* the **special shapes** placed on the envelope (domes, tubes, revolved and mesh shapes,
  :mod:`envelopelab.project.shapes`), part of the design state since version 2, with
  their panel layouts (seam turn, panel widths, horizontal splits) since version 4 and
  the lines their splits follow since version 13;
* the **panel colours** (a visual layer: the display colour of envelope panels and
  special-shape pieces, :mod:`envelopelab.project.colours`) and the **overlays**
  (appliqué patches sewn on top of the envelope, :mod:`envelopelab.project.overlays`)
  since version 8;
* the **lift-chart settings** (the curves the build-pack lift charts draw and the
  top-to-mean temperature offset, :mod:`envelopelab.project.lift_chart_settings`) since
  version 9, with the mean-temperature model and the mouth temperature rise since
  version 10 and the crown temperature limit since version 11.

Version 1 files (no shapes) are read as version 2 files with no shapes (ADR-0020).

All lengths are in m, angles in degrees (pattern annotations only; a boundary format
for builders), temperatures in K and pressures in Pa.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from envelopelab.curves.spec import CurveSpec
from envelopelab.design.model import DesignDocument, load_design_document
from envelopelab.project.colours import PanelColours
from envelopelab.project.lift_chart_settings import LiftChartSettings
from envelopelab.project.overlays import OverlaySpec
from envelopelab.project.shapes import ShapeSpec
from envelopelab.project.symmetry import SymmetryAxis

PROJECT_FORMAT: Literal["envelopelab.project"] = "envelopelab.project"
PROJECT_FORMAT_VERSION: Literal[17] = 17
#: Older versions :func:`load_project_text` still reads (see :func:`migrate_project_data`).
READABLE_FORMAT_VERSIONS: tuple[int, ...] = tuple(range(1, PROJECT_FORMAT_VERSION + 1))
PROJECT_SUFFIX = ".elproj"

NotchEdge = Literal["left", "right", "bottom", "top"]
SolverName = Literal["envelopelab-preview", "calculix"]

#: Display label per solver. The GUI shows these on every result.
SOLVER_LABELS: dict[str, str] = {
    "envelopelab-preview": "Preview (dynamic relaxation)",
    "calculix": "CalculiX verification",
}


def utc_now() -> datetime:
    """Current UTC time, rounded to the second."""
    return datetime.now(UTC).replace(microsecond=0)


class Notch(BaseModel):
    """A notch (match mark) on a panel edge.

    Attributes
    ----------
    edge : {"left", "right", "bottom", "top"}
        Finished edge that carries the notch.
    position : float
        Position along the edge from its lower or left end, fraction in [0, 1].
    """

    model_config = ConfigDict(extra="forbid")

    edge: NotchEdge
    position: float = Field(ge=0.0, le=1.0)


class TapePath(BaseModel):
    """A tape sewn onto a panel (not along a seam).

    Attributes
    ----------
    name : str
        Tape name.
    points : list of (float, float)
        Polyline in panel coordinates (x across, y up from the finished bottom seam), m.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    points: list[tuple[float, float]] = Field(min_length=2)


class FeatureLocation(BaseModel):
    """Where a design feature (vent, appendage hole, appliqué) sits on a panel.

    Attributes
    ----------
    feature : int
        Index into ``DesignDocument.features``.
    x, y : float
        Centre in panel coordinates, m.
    radius : float
        Finished radius of the opening or appliqué, m.
    """

    model_config = ConfigDict(extra="forbid")

    feature: int = Field(ge=0)
    x: float
    y: float
    radius: float = Field(gt=0.0)


class ManualOutline(BaseModel):
    """A finished panel outline edited by hand (a flagged manual override).

    Attributes
    ----------
    points : list of (float, float)
        Finished outline in panel coordinates, m, counter-clockwise.
    created : datetime
        When the override was made (UTC).
    reason : str
        Free text entered by the user or the editor that made the change.
    base_hash : str
        SHA-256 of the design geometry the override was drawn over.
    side : CurveSpec or None
        The right side as anchors and handles (ADR-0081): an open curve from the
        bottom-right corner up to the top-right corner, panel coordinates, m. ``points``
        are then drawn from it, the left side its mirror image
        (:func:`~envelopelab.project.gore_design.side_outline`). None: points only.
    """

    model_config = ConfigDict(extra="forbid")

    points: list[tuple[float, float]] = Field(min_length=3)
    created: datetime
    reason: str = "manual edit in the 2D pattern editor"
    base_hash: str = ""
    side: CurveSpec | None = None

    @model_serializer(mode="wrap")
    def _without_side(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Left out while unset, so point overrides are stored as before (ADR-0081).
        data: dict[str, Any] = handler(self)
        if data.get("side", 0) is None:
            data.pop("side")
        return data

    @model_validator(mode="after")
    def _open_side(self) -> ManualOutline:
        if self.side is not None and self.side.closed:
            raise ValueError("a manual outline's side is an open curve, bottom to top")
        return self


class RowPattern(BaseModel):
    """Pattern annotations of one panel row (every gore uses the same piece).

    Attributes
    ----------
    label_text : str, optional
        Printed label; default ``PANEL <letter> x<N>``.
    grain_angle_deg : float
        Warp direction, degrees counter-clockwise from the panel x axis (across the gore).
    zone : str, optional
        Material zone (key of ``DesignDocument.zones``); default the first zone.
    seam_allowance : float, optional
        Seam allowance of this row, m; default the first seam type's allowance.
    notches, tape_paths, feature_locations : list
        See :class:`Notch`, :class:`TapePath`, :class:`FeatureLocation`.
    manual_outline : ManualOutline, optional
        Manual override of the finished outline.
    """

    model_config = ConfigDict(extra="forbid")

    label_text: str | None = None
    grain_angle_deg: float = 0.0
    zone: str | None = None
    seam_allowance: float | None = Field(default=None, ge=0.0)
    notches: list[Notch] = Field(default_factory=list)
    tape_paths: list[TapePath] = Field(default_factory=list)
    feature_locations: list[FeatureLocation] = Field(default_factory=list)
    manual_outline: ManualOutline | None = None


class PatternSet(BaseModel):
    """Pattern annotations keyed by panel-row letter."""

    model_config = ConfigDict(extra="forbid")

    rows: dict[str, RowPattern] = Field(default_factory=dict)

    def row(self, letter: str) -> RowPattern:
        """Annotations of row ``letter`` (defaults when none were made)."""
        return self.rows.get(letter, RowPattern())


class ConstraintLocks(BaseModel):
    """Constraint locks of the standard-gore editor.

    A lock holds its value (m, m^3 or a count) from the moment it was switched on; edits
    of the profile are corrected to keep every locked quantity (see
    :func:`envelopelab.project.gore_design.apply_locks`). ``mouth_diameter`` and
    ``top_diameter`` hold the diameters of the profile's end points: the mouth and the
    top (parachute) hole, m.
    """

    model_config = ConfigDict(extra="forbid")

    height: float | None = Field(default=None, gt=0.0)
    volume: float | None = Field(default=None, gt=0.0)
    max_diameter: float | None = Field(default=None, gt=0.0)
    mouth_diameter: float | None = Field(default=None, gt=0.0)
    top_diameter: float | None = Field(default=None, gt=0.0)
    gore_count: int | None = Field(default=None, ge=3)


class ProfileTarget(BaseModel):
    """Intended inflated tape line of a standard-gore design under profile compensation.

    While a design's profile is compensated for the solved shape
    (:func:`envelopelab.project.edits.compensate_profile`), the drawn control points are
    the *cut* line and this is the line the builder wants to fly. Like the locks it is an
    editor setting, not part of the design state.

    Attributes
    ----------
    control_points : list of (float, float)
        Radius and height, m, mouth first (at least two).
    interpolation : {"spline", "linear"}
        How the points are joined.
    created : datetime
        When compensation started (UTC).
    step_deviations : list of float
        Largest distance of the solved tape line from this target before each
        compensation step, m (oldest first): the convergence history of the compensation.
    """

    model_config = ConfigDict(extra="forbid")

    control_points: list[tuple[float, float]] = Field(min_length=2)
    interpolation: Literal["spline", "linear"] = "spline"
    created: datetime = Field(default_factory=lambda: utc_now())
    step_deviations: list[float] = Field(default_factory=list)


class DesignState(BaseModel):
    """Everything that is edited: the design document, its pattern annotations, the
    special shapes placed on it, the symmetry axes, the panel colours, the overlays
    (appliqués sewn on the envelope) and the lift-chart settings."""

    model_config = ConfigDict(extra="forbid")

    design: DesignDocument
    patterns: PatternSet = Field(default_factory=PatternSet)
    shapes: list[ShapeSpec] = Field(default_factory=list)
    symmetry_axes: list[SymmetryAxis] = Field(default_factory=list)
    colours: PanelColours = Field(default_factory=PanelColours)
    overlays: list[OverlaySpec] = Field(default_factory=list)
    lift_chart: LiftChartSettings = Field(default_factory=LiftChartSettings)

    @model_validator(mode="after")
    def _unique_shape_names(self) -> DesignState:
        names = [s.name for s in self.shapes]
        if len(set(names)) != len(names):
            raise ValueError("special shape names must be unique")
        every = names + [o.name for o in self.overlays]
        if len(set(every)) != len(every):
            raise ValueError("special shape and overlay names must be unique")
        axes = [a.name for a in self.symmetry_axes]
        if len(set(axes)) != len(axes):
            raise ValueError("symmetry axis names must be unique")
        for s in self.shapes:
            if s.mirror is not None and (s.mirror.of not in names or s.mirror.axis not in axes):
                raise ValueError(f"{s.name}: mirror of an unknown shape or axis")
        return self


class Snapshot(BaseModel):
    """A named copy of the design state."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    created: datetime
    state: DesignState
    content_hash: str


class DesignVersion(BaseModel):
    """A committed design version (``meta.version_id`` with its parent)."""

    model_config = ConfigDict(extra="forbid")

    version_id: str
    parent_id: str | None
    created: datetime
    message: str
    content_hash: str
    state: DesignState


class ProvenanceEntry(BaseModel):
    """One entry of the append-only provenance log."""

    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    action: str
    target: str
    detail: str


class RunFinding(BaseModel):
    """A solver warning or error kept with a run record."""

    model_config = ConfigDict(extra="forbid")

    code: str
    severity: str
    message: str


class RunRecord(BaseModel):
    """Summary and provenance of one structural solve.

    Attributes
    ----------
    run_id : str
        Unique id (also the result file name).
    solver : {"envelopelab-preview", "calculix"}
        Solver identifier.
    solver_version : str
        Solver version.
    status : str
        ``converged`` or why the solve stopped.
    converged : bool
        True only when every convergence criterion was met.
    residual : float
        Final residual (see ``residual_measure``), dimensionless.
    residual_measure : str
        What the residual means for this solver.
    iterations : int
        Iterations (preview) or recorded CalculiX iterations.
    run_time : float
        Wall time, s.
    n_nodes, n_elements, n_tape_elements : int
        Mesh size.
    mesh_target_mm : float
        Target edge length of the mesh, mm (a boundary format).
    load_case : str
        Operating-condition label.
    material_sources : list of str
        Distinct source tags of the materials used.
    design_content_hash : str
        Design document hash at solve time.
    input_fingerprint : str
        Fingerprint of the ``simulation`` artifact at solve time.
    volume, lift, height, max_width : float
        m^3, N, m, m.
    findings : list of RunFinding
        Warnings and errors.
    manifest : dict
        Run manifest (git commit, dependency versions, seed, ...).
    result_file : str, optional
        Result arrays, relative to the project directory.
    """

    model_config = ConfigDict(extra="forbid")

    run_id: str
    created: datetime
    solver: SolverName
    solver_version: str
    status: str
    converged: bool
    residual: float
    residual_measure: str
    iterations: int
    run_time: float
    n_nodes: int
    n_elements: int
    n_tape_elements: int
    mesh_target_mm: float
    load_case: str
    material_sources: list[str]
    design_content_hash: str
    input_fingerprint: str
    volume: float
    lift: float
    height: float
    max_width: float
    findings: list[RunFinding] = Field(default_factory=list)
    manifest: dict[str, Any] = Field(default_factory=dict)
    result_file: str | None = None

    @property
    def solver_label(self) -> str:
        """Human-readable solver name."""
        return SOLVER_LABELS[self.solver]

    @property
    def error_count(self) -> int:
        """Number of error-level findings."""
        return sum(f.severity == "error" for f in self.findings)


class ShapeRunRecord(BaseModel):
    """Summary and provenance of one special-shape simulation (version 3).

    The shape's sub-model solved with its skin sewn from the cut pieces
    (:func:`envelopelab.features.primitives.primitive_appendage`). The skin as solved is
    kept in the result file for display (:mod:`envelopelab.project.shape_runs`).

    Attributes
    ----------
    run_id : str
        Unique id (also the result file name).
    shape : str
        Name of the special shape.
    simulation_key : str
        Key of the inputs the shape was solved with (its specification, the envelope it
        sits on and the envelope's load case, materials and tapes); the result is current
        while the shape's key now is the same.
    solver, solver_version : str
        Solver identifier and version.
    status : str
        ``converged`` or why the solve stopped.
    converged : bool
        True only when every convergence criterion was met.
    residual : float
        Final residual (see ``residual_measure``), dimensionless.
    residual_measure : str
        What the residual means.
    iterations : int
        Solver iterations.
    run_time : float
        Wall time, s.
    n_nodes, n_elements : int
        Mesh size of the sub-model.
    mesh_target_mm : float
        Target edge length, mm (a boundary format).
    load_case : str
        Operating-condition label.
    material_sources : list of str
        Distinct source tags of the materials and tapes used.
    design_content_hash : str
        Design document hash at solve time.
    pieces : int
        Number of skin gores or panels.
    metrics : dict of str to float
        ``projected_height_m``, ``initial_projected_height_m`` (m),
        ``chamber_pressure_pa`` (Pa), ``skin_wrinkled_fraction`` (-),
        ``rim_tape_max_tension_n`` (N), ``footprint_max_normal_displacement_m`` (m).
    fos : dict of str to float
        Lowest factor of safety per region (dimensionless).
    findings : list of RunFinding
        Warnings and errors.
    manifest : dict
        Run manifest (git commit, dependency versions, seed, ...).
    result_file : str, optional
        Skin as solved (display arrays), relative to the project directory.
    envelope_run_id : str, optional
        The envelope run the shape was solved with (None: solved on its own).
    """

    model_config = ConfigDict(extra="forbid")

    run_id: str
    created: datetime
    shape: str
    simulation_key: str
    solver: str
    solver_version: str
    status: str
    converged: bool
    residual: float
    residual_measure: str
    iterations: int
    run_time: float
    n_nodes: int
    n_elements: int
    mesh_target_mm: float
    load_case: str
    material_sources: list[str]
    design_content_hash: str
    pieces: int
    metrics: dict[str, float]
    fos: dict[str, float]
    findings: list[RunFinding] = Field(default_factory=list)
    manifest: dict[str, Any] = Field(default_factory=dict)
    result_file: str | None = None
    envelope_run_id: str | None = None


class ReferenceProfile(BaseModel):
    """A profile drawn over the design for comparison (``envelopelab.project.references``).

    It keeps its own copy of the outline, so it does not change when the design or the
    file it came from changes.

    Attributes
    ----------
    name : str
        Shown on the canvas.
    source : str
        Where it came from: a file path, or a snapshot of the design with its time.
    r, z : list of float
        Outline from the mouth to the top opening, m (radius, height).
    visible : bool
        Drawn on the profile canvas.
    z_offset : float
        Vertical shift for display and comparison, m (to align with the design).
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    source: str = ""
    r: list[float] = Field(min_length=2)
    z: list[float] = Field(min_length=2)
    visible: bool = True
    z_offset: float = 0.0

    @model_validator(mode="after")
    def validate_points(self) -> ReferenceProfile:
        if len(self.r) != len(self.z):
            raise ValueError("a reference profile needs as many radii as heights")
        if any(v < 0.0 for v in self.r):
            raise ValueError("reference radii must be non-negative")
        return self


class Project(BaseModel):
    """An EnvelopeLab project file (``envelopelab.project`` v3)."""

    model_config = ConfigDict(extra="forbid")

    format: Literal["envelopelab.project"] = PROJECT_FORMAT
    format_version: Literal[17] = PROJECT_FORMAT_VERSION
    state: DesignState
    locks: ConstraintLocks = Field(default_factory=ConstraintLocks)
    profile_target: ProfileTarget | None = None
    snapshots: list[Snapshot] = Field(default_factory=list)
    versions: list[DesignVersion] = Field(default_factory=list)
    provenance: list[ProvenanceEntry] = Field(default_factory=list)
    runs: list[RunRecord] = Field(default_factory=list)
    shape_runs: list[ShapeRunRecord] = Field(default_factory=list)
    references: list[ReferenceProfile] = Field(default_factory=list)


def state_to_data(state: DesignState) -> dict[str, Any]:
    """JSON data of a design state (design with its content hash); the panel colours
    only when some panel is coloured, the overlays only when there are any and the
    lift-chart settings only when they differ from the defaults."""
    data: dict[str, Any] = {
        "design": state.design.with_updated_hash().model_dump(by_alias=True, mode="json"),
        "patterns": state.patterns.model_dump(mode="json"),
        "shapes": [s.model_dump(mode="json") for s in state.shapes],
        "symmetry_axes": [a.model_dump(mode="json") for a in state.symmetry_axes],
    }
    if not state.colours.is_empty():
        data["colours"] = state.colours.to_data()
    if state.overlays:
        data["overlays"] = [o.model_dump(mode="json") for o in state.overlays]
    if not state.lift_chart.is_default():
        data["lift_chart"] = state.lift_chart.to_data()
    return data


def state_from_data(data: dict[str, Any]) -> DesignState:
    """Design state from JSON data; the design content hash is checked."""
    design = load_design_document(json.dumps(data["design"]))
    return DesignState.model_validate(
        {
            "design": design,
            "patterns": PatternSet.model_validate(data["patterns"]),
            "shapes": data.get("shapes", []),
            "symmetry_axes": data.get("symmetry_axes", []),
            "colours": data.get("colours") or {},
            "overlays": data.get("overlays") or [],
            "lift_chart": data.get("lift_chart") or {},
        }
    )


def migrate_project_data(raw: dict[str, Any]) -> dict[str, Any]:
    """Bring project file data of any readable version to the current version.

    Version 1 states have no ``shapes``; they read as states without special shapes.
    Versions 1 and 2 have no ``shape_runs``; they read as projects without saved shape
    simulations. Versions 1 to 3 have no shape panel layouts (``seam_offset_deg``,
    ``panel_widths``, ``splits``); their shapes read with equal, unturned, unsplit pieces
    (ADR-0040), and no symmetry axes or mirror twins (ADR-0043). Versions 1 to 4 have no
    crown layouts (``crown_seam_offset_deg``, ``crown_panel_widths``, ``cap_shift``,
    ``cap_direction_deg``); their seams meet the crown as they leave the rim and their
    caps are centred (ADR-0049). Versions 1 to 5 have no relative meeting points
    (``cap_across``, ``cap_up``); their caps are placed by ``cap_shift`` as before
    (ADR-0052). Versions 1 to 6 have no crown outlines (``crown_shape``); their caps are
    circles (ADR-0054). Versions 1 to 7 have no panel colours (``colours``); their panels
    read as uncoloured (ADR-0055), and no overlays (ADR-0056). Versions 1 to 8 have no
    lift-chart settings (``lift_chart``); they read with the default settings
    (ADR-0059). Versions 1 to 9 have no mean-temperature model (``lift_chart.mean_model``,
    ``mouth_excess``); they read with the defaults, the envelope-shape model (ADR-0060).
    Versions 1 to 10 have no crown temperature limit setting (``lift_chart.top_limit``);
    they read with the limit from the fabrics (ADR-0061).
    Versions 1 to 11 have no panel standardization (a shape's ``standardize``); their
    shapes read as not standardized (ADR-0067). Versions 1 to 12 have no split lines (a
    shape's ``split_lines``); their horizontal splits read as circles (ADR-0070).
    Versions 1 to 13 store a shape's extra feed holes at envelope positions (``gore``,
    ``tape_position``, ``across`` as a fraction of the gore); they are converted to
    distances from the shape's base point on that state's envelope (ADR-0071).
    Versions 1 to 14 have no anchor curves for revolved profiles (a shape's ``curve``);
    their profiles read as points (ADR-0077). Versions 1 to 15 have no anchor-curve
    outlines for overlays and crown caps (``outline``/``kind`` ``curve`` with ``curve``);
    their outlines read as before (ADR-0080). Versions 1 to 16 have no anchor-curve side
    for manual panel outlines (``manual_outline.side``); their outlines read as points
    (ADR-0081).

    Raises
    ------
    ValueError
        For a version this release cannot read.
    """
    version = raw.get("format_version")
    if version not in READABLE_FORMAT_VERSIONS:
        raise ValueError(f"unsupported project format version {version!r}")
    if version == 1:
        states = [raw["state"]] + [
            i["state"] for k in ("snapshots", "versions") for i in raw.get(k, [])
        ]
        for state in states:
            state.setdefault("shapes", [])
    if version in (1, 2):
        raw.setdefault("shape_runs", [])
    if version < 14:
        for state in [raw["state"]] + [
            i["state"] for k in ("snapshots", "versions") for i in raw.get(k, [])
        ]:
            _relative_feed_holes(state)
    raw["format_version"] = PROJECT_FORMAT_VERSION
    return raw


def _relative_feed_holes(state: dict[str, Any]) -> None:
    """Convert a state's feed holes stored at envelope positions (versions 1 to 13) to
    distances from their shape's base point (ADR-0071), on that state's envelope."""
    shapes = [s for s in state.get("shapes", []) if s.get("feed_holes")]
    if not shapes:
        return
    from envelopelab.project.shapes import ShapePlacement, envelope_surface, relative_hole

    design = load_design_document(json.dumps(state["design"]))
    surface = envelope_surface(design, PatternSet.model_validate(state.get("patterns") or {}))
    for shape in shapes:
        placement = ShapePlacement.model_validate(shape["placement"])
        shape["feed_holes"] = [
            relative_hole(
                placement,
                surface,
                float(h["tape_position"]),
                surface.theta_at(int(h["gore"]), float(h.get("across", 0.0))),
                float(h["radius"]),
            ).model_dump(mode="json")
            if "gore" in h
            else h
            for h in shape["feed_holes"]
        ]


def _project_to_data(project: Project) -> dict[str, Any]:
    data = project.model_dump(mode="json", by_alias=True)
    if data.get("profile_target") is None:
        # Files without compensation stay as they were before the key existed.
        data.pop("profile_target", None)
    data["state"] = state_to_data(project.state)
    for snap, raw in zip(project.snapshots, data["snapshots"], strict=True):
        raw["state"] = state_to_data(snap.state)
    for version, raw in zip(project.versions, data["versions"], strict=True):
        raw["state"] = state_to_data(version.state)
    return data


def dump_project(project: Project) -> str:
    """Project file text (sorted, indented JSON)."""
    return json.dumps(_project_to_data(project), indent=2, sort_keys=True, ensure_ascii=False)


def load_project_text(text: str) -> Project:
    """Parse project file text.

    Raises
    ------
    ValueError
        For another format, an unsupported version or a design content-hash mismatch.
        Older readable versions are migrated (:func:`migrate_project_data`).
    """
    raw = json.loads(text)
    if raw.get("format") != PROJECT_FORMAT:
        raise ValueError(f"not an EnvelopeLab project (format {raw.get('format')!r})")
    raw = migrate_project_data(raw)
    raw["state"] = state_from_data(raw["state"])
    for key in ("snapshots", "versions"):
        for item in raw.get(key, []):
            item["state"] = state_from_data(item["state"])
    return Project.model_validate(raw)


def runs_dir(path: str | Path) -> Path:
    """Directory holding the result arrays of the project at ``path``."""
    p = Path(path)
    return p.with_name(p.name + ".runs")


def save_project(project: Project, path: str | Path) -> Path:
    """Write a project file atomically (write to a temporary file, then rename)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(dump_project(project), encoding="utf-8")
    tmp.replace(target)
    return target


def load_project(path: str | Path) -> Project:
    """Read a project file."""
    return load_project_text(Path(path).read_text(encoding="utf-8"))


def save_result_arrays(path: Path, arrays: dict[str, np.ndarray]) -> Path:
    """Write run result arrays (``.npz``, no pickles)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        np.savez_compressed(handle, **arrays)  # type: ignore[arg-type]
    return path


def load_result_arrays(path: Path) -> dict[str, np.ndarray]:
    """Read run result arrays written by :func:`save_result_arrays`."""
    with np.load(path, allow_pickle=False) as data:
        return {k: np.asarray(data[k]) for k in data.files}
