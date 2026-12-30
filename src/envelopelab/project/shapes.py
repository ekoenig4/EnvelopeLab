"""Special shapes stored in a project: the data of every dome, tube, revolved and mesh shape.

A project's design state holds a list of shape specifications next to the design
document (project format version 2, ADR-0020). Each one is plain data (metres, degrees)
that :func:`to_primitive` turns into a primitive of :mod:`envelopelab.features.primitives`
and :func:`shape_design` places on the design's envelope. The specifications are part of
the undoable design state, of snapshots and versions, and of the ``shapes`` input group of
the dependency graph.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING, Annotated, Any, Literal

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
from envelopelab.project.symmetry import MirrorLink, SymmetryAxis

if TYPE_CHECKING:
    from envelopelab.design.model import DesignDocument
    from envelopelab.features.primitives import EnvelopeSurface, Primitive, PrimitiveDesign
    from envelopelab.project.model import PatternSet
    from envelopelab.solvers.membrane import FloatArray

__all__ = ["MirrorLink", "SymmetryAxis"]

ShapeKind = Literal["dome", "tube", "revolved", "mesh"]
SHAPE_KINDS: tuple[ShapeKind, ...] = ("dome", "tube", "revolved", "mesh")
#: A dragged base point stays this far inside the ends of the load tape, m (source:
#: assumed; a placement needs 0 < tape position < tape length).
DRAG_MARGIN = 1e-3
#: Least finished width of a panel's top where it is sewn to the cap, m (source: assumed:
#: a top edge this wide can still be sewn and taped by hand).
CAP_PANEL_TOP_WIDTH = 0.10
#: An automatic cap's diameter is at most this fraction of the shape's base diameter
#: (source: assumed; keeps the cap on the top of small shapes).
CAP_MAX_FRACTION = 0.5
#: Most horizontal splits of a shape (one tier letter each, A to Z).
MAX_SPLITS = 25
#: Range of a custom split line's seam heights, fractions (source: assumed; the
#: primitive's least split gap from the rim and the top, ADR-0070).
SPLIT_SEAM_RANGE = (0.03, 0.97)


class ShapePlacement(BaseModel):
    """Where a shape sits on the envelope (see ``envelopelab.features.primitives.Placement``).

    Attributes
    ----------
    gore : int
        Gore number of the base point, from 1.
    tape_position : float
        Tape arc length of the base point from the mouth, m.
    across : float
        Fraction of the gore width from its centreline, in [-0.5, 0.5].
    lean_deg : float
        Lean of the axis from the envelope normal, deg.
    lean_toward_deg : float
        Direction of the lean, deg (0 up the tape, 90 towards the next gore).
    """

    model_config = ConfigDict(extra="forbid")

    gore: int = Field(ge=1)
    tape_position: float = Field(gt=0.0)
    across: float = Field(default=0.0, ge=-0.5, le=0.5)
    lean_deg: float = Field(default=0.0, ge=0.0, le=75.0)
    lean_toward_deg: float = 0.0


class FeedHole(BaseModel):
    """A feed hole cut in the envelope inside a shape's footprint, placed from the shape's
    base point so it moves with the shape (project format 14, ADR-0071).

    Attributes
    ----------
    across : float
        Distance of the centre round the envelope from the base point, along the parallel
        at the hole's tape position, m; positive towards the next gore.
    up : float
        Distance of the centre up the tape from the base point, m (negative: down).
    radius : float
        Finished radius, m.
    """

    model_config = ConfigDict(extra="forbid")

    across: float = 0.0
    up: float = 0.0
    radius: float = Field(gt=0.0)


class SplitLineSpec(BaseModel):
    """The line a horizontal split follows round the shape (ADR-0070).

    Attributes
    ----------
    kind : {"circle", "footprint", "custom"}
        ``circle``: at the split's fraction of the profile from the base circle (a mesh
        shape: a plane square to its axis), as without a line; ``footprint``: at that
        fraction of every seam's length from the rim (a mesh shape: of the height above
        the rim), parallel to the rim; ``custom``: at its own fraction at every seam.
    seams : list of float
        For ``custom``: the split's fraction at every seam from the rim, seam 1 (the left
        of piece 1) first, each in (0, 1); the split runs smoothly round between them.
        Empty otherwise.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["circle", "footprint", "custom"] = "circle"
    seams: list[float] = Field(default_factory=list)

    @model_validator(mode="after")
    def _seams_for_custom(self) -> SplitLineSpec:
        if self.kind == "custom":
            if not self.seams:
                raise ValueError("seams: a custom split line needs a height at every seam")
            if any(not 0.0 < f < 1.0 for f in self.seams):
                raise ValueError("seams: every height must lie within (0, 1)")
        elif self.seams:
            raise ValueError("seams: only a custom split line has seam heights")
        return self


class _ShapeBase(BaseModel):
    """Fields every shape has.

    Attributes
    ----------
    name : str
        Shape name (piece labels and file names start with it; unique in a project).
    placement : ShapePlacement
        Base point and lean.
    marks_per_piece : int
        Match marks per skin piece.
    feed_hole_radius : float or None
        Radius of the hole cut in the envelope under the base point to fill the shape, m
        (None: no centred hole).
    feed_holes : list of FeedHole
        More feed holes anywhere inside the footprint, placed from the base point (they
        move with the shape, ADR-0071). A shape without any feed hole
        cannot be simulated as a fed chamber.
    seam_allowance : float
        Seam allowance round the skin pieces, m.
    fabric : str or None
        Fabric id of the skin (None: the fabric of the envelope row it sits on).
    cap_diameter : float or None
        Diameter of the cap the tops of the skin pieces are sewn round, m, where they
        would otherwise meet in a point (a dome, a revolved profile ending on the axis, a
        pointed tube, a mesh). None: automatic (:func:`cap_diameter`); 0: no cap, the
        pieces meet in a point.
    seam_offset_deg : float
        Turn of every seam round the shape's axis, deg: the first gore or panel is
        centred this far round from the direction up the tape (0), towards the previous
        gore (90; the shape's frame turns from up the tape towards the previous gore,
        unlike the lean). Where the panels meet.
    panel_widths : list of float
        Relative width of every gore or panel round the axis, one per piece, piece 1
        first (empty: all equal). ``[2, 1, 1]`` makes piece 1 half the shape.
    splits : list of float
        Horizontal splits: where every gore or panel is cut across, as fractions of the
        profile's length from the base circle to the tip (a mesh shape: of the height of
        its top above the base point along its axis, ADR-0069), increasing in (0, 1). The
        tiers are sewn edge to edge; their pieces are labelled ``A`` (at the rim), ``B``,
        ...
    split_lines : list of SplitLineSpec
        The line every split follows round the shape, one per split (ADR-0070; empty:
        all circles). A custom line's split fraction is the mean of its seam heights.
        Left out of the data while empty.
    crown_seam_offset_deg : float or None
        Where the seams meet the cap (or the tip) round the axis: the seam turn there, deg,
        as ``seam_offset_deg`` at the rim (None: the same as at the rim). The seams turn
        smoothly from the rim to the crown (ADR-0049). Not for mesh shapes.
    crown_panel_widths : list of float
        Relative widths of the gores or panels at the crown (empty: as at the rim).
    cap_shift : float
        Move the cap off the tip: its centre this far down the skin from the tip, m (0:
        centred). It must still cover the tip. Domes and revolved shapes with a cap.
    cap_direction_deg : float
        Direction round the axis the cap moves towards, deg (0 up the tape, 90 towards
        the previous gore, as the seam turn).
    cap_across, cap_up : float
        Where the panels meet (the cap's centre), seen from above the shape, as fractions
        of its widest radius from the tip: across (towards the next gore) and up (up the
        tape), each -1 to 1 with ``cap_across² + cap_up² <= 1`` (0, 0: the tip). They move
        with the shape when it is resized (ADR-0052); use them or ``cap_shift``, not both.
        A dome or revolved shape needs a cap (the panels meet round its edge); a mesh
        shape's seams are cut about the line through the point instead (with or without
        a cap). Not for tubes.
    crown_shape : CrownShapeSpec or None
        Shape of the cap seen from above round where the panels meet (ADR-0054; None: a
        circle of ``cap_diameter``). Domes, revolved and mesh shapes with a cap.
    group : str or None
        Name of the object the shape belongs to (several shapes with the same group are
        moved, mirrored and exported together, :mod:`envelopelab.project.shape_groups`;
        None: on its own).
    mirror : MirrorLink or None
        For a mirror twin: the shape it mirrors and the symmetry axis it is mirrored
        across (:mod:`envelopelab.project.symmetry`); the twin is kept the mirror image
        of that shape after every edit. None: an ordinary shape.
    standardize : bool
        Standardize the panels in the build pack (ADR-0067): the rim-tier gores or panels
        that differ only where the rim meets the envelope are cut from one template, the
        deepest, with every other piece's own rim line drawn on it to trim to. A mirror
        twin follows its shape. It changes only the build pack (not the shape or its
        simulation), and is left out of the data while off.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_\- ]+$")
    placement: ShapePlacement
    marks_per_piece: int = Field(default=2, ge=1, le=8)
    feed_hole_radius: float | None = Field(default=None, gt=0.0)
    feed_holes: list[FeedHole] = Field(default_factory=list)
    seam_allowance: float = Field(default=0.0125, ge=0.0)
    fabric: str | None = None
    cap_diameter: float | None = Field(default=None, ge=0.0)
    seam_offset_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    panel_widths: list[float] = Field(default_factory=list)
    splits: list[float] = Field(default_factory=list, max_length=MAX_SPLITS)
    split_lines: list[SplitLineSpec] = Field(default_factory=list, max_length=MAX_SPLITS)
    crown_seam_offset_deg: float | None = Field(default=None, ge=-180.0, le=180.0)
    crown_panel_widths: list[float] = Field(default_factory=list)
    cap_shift: float = Field(default=0.0, ge=0.0)
    cap_direction_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    cap_across: float = Field(default=0.0, ge=-1.0, le=1.0)
    cap_up: float = Field(default=0.0, ge=-1.0, le=1.0)
    crown_shape: CrownShapeSpec | None = None
    group: str | None = Field(
        default=None, min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_\- ]+$"
    )
    mirror: MirrorLink | None = None
    standardize: bool = False

    @model_serializer(mode="wrap")
    def _without_defaults(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Off, the setting is left out, so files, shape keys and fingerprints of shapes
        # that do not use it are as they were before it existed (ADR-0067).
        data: dict[str, Any] = handler(self)
        if not data.get("standardize", True):
            data.pop("standardize")
        if not data.get("split_lines", True):  # all circles (ADR-0070)
            data.pop("split_lines")
        if "curve" in data and data["curve"] is None:  # a point profile (ADR-0077)
            data.pop("curve")
        return data

    @model_validator(mode="after")
    def _layout(self) -> _ShapeBase:
        count = piece_count(self)  # type: ignore[arg-type]
        if self.panel_widths and len(self.panel_widths) != count:
            raise ValueError(
                f"panel_widths: {len(self.panel_widths)} widths for {count} gores or panels"
            )
        if any(not w > 0.0 for w in self.panel_widths):
            raise ValueError("panel_widths: every width must be positive")
        if any(not 0.0 < f < 1.0 for f in self.splits) or any(
            b <= a for a, b in zip(self.splits, self.splits[1:], strict=False)
        ):
            raise ValueError("splits: fractions must increase within (0, 1)")
        if self.split_lines and len(self.split_lines) != len(self.splits):
            raise ValueError(
                f"split_lines: {len(self.split_lines)} lines for {len(self.splits)} splits"
            )
        for k, line in enumerate(self.split_lines):
            if line.kind == "custom" and len(line.seams) != count:
                raise ValueError(
                    f"split_lines: split {k + 1} has {len(line.seams)} seam heights for "
                    f"{count} seams"
                )
        if self.crown_panel_widths and len(self.crown_panel_widths) != count:
            raise ValueError(
                f"crown_panel_widths: {len(self.crown_panel_widths)} widths for {count} gores "
                "or panels"
            )
        if any(not w > 0.0 for w in self.crown_panel_widths):
            raise ValueError("crown_panel_widths: every width must be positive")
        if getattr(self, "kind", None) == "mesh" and (
            self.crown_seam_offset_deg is not None or self.crown_panel_widths or self.cap_shift
        ):
            raise ValueError("a mesh shape's seams and cap cannot be moved at the crown")
        if self.cap_shift and getattr(self, "kind", None) == "tube":
            raise ValueError("cap_shift: a tube's tip disc cannot be moved off its axis")
        if self.crown_shape is not None and getattr(self, "kind", None) == "tube":
            raise ValueError("crown_shape: a tube's tip disc stays round")
        relative = bool(self.cap_across or self.cap_up)
        if relative:
            if getattr(self, "kind", None) == "tube":
                raise ValueError("cap_across, cap_up: a tube's panels meet on its axis")
            if self.cap_shift:
                raise ValueError(
                    "cap_across, cap_up: set where the panels meet either as fractions or "
                    "with cap_shift, not both"
                )
            if math.hypot(self.cap_across, self.cap_up) > 1.0 + 1e-9:
                raise ValueError(
                    "cap_across, cap_up: the meeting point must lie inside the shape seen "
                    "from above (across² + up² at most 1)"
                )
        return self


class CrownShapeSpec(BaseModel):
    """Shape of a special shape's crown cap seen from above, round where its panels meet
    (:mod:`envelopelab.features.crown`, ADR-0054). Lengths in m, angles in deg.

    Attributes
    ----------
    kind : {"footprint", "ellipse", "polygon", "outline", "curve"}
        The shape's footprint scaled to the cap's size; an ellipse; a polygon through
        corner points; an outline imported from a DXF or SVG file (its points kept here);
        or a closed curve of anchors and handles (``curve``, ADR-0080).
    width, length : float
        An ellipse's width across the gores and length up the tape, m.
    turn_deg : float
        Turn of an ellipse, footprint or imported outline, deg (from across towards up).
    points : list of (float, float)
        A polygon's corners, m (across towards the next gore, up the tape, from where the
        panels meet); an imported outline's points in the drawing's units (scaled to the
        cap's diameter, its widest width).
    smooth : bool
        A polygon's edges are a smooth curve through its corners.
    source : str
        The file an imported outline was read from (for information).
    curve : CurveSpec or None
        A curve outline: closed, m across and up from where the panels meet.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["footprint", "ellipse", "polygon", "outline", "curve"]
    width: float = Field(default=0.0, ge=0.0)
    length: float = Field(default=0.0, ge=0.0)
    turn_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    points: list[tuple[float, float]] = Field(default_factory=list)
    smooth: bool = False
    source: str = ""
    curve: CurveSpec | None = None

    @model_serializer(mode="wrap")
    def _without_curve(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Left out while unset, so other outlines are stored as before (ADR-0080).
        data: dict[str, Any] = handler(self)
        if data.get("curve", 0) is None:
            data.pop("curve")
        return data

    @model_validator(mode="after")
    def _complete(self) -> CrownShapeSpec:
        if self.kind == "curve" and (self.curve is None or not self.curve.closed):
            raise ValueError("crown_shape: a curve outline needs a closed curve of anchors")
        if self.kind == "ellipse" and not (self.width > 0.0 and self.length > 0.0):
            raise ValueError("crown_shape: an ellipse needs a positive width and length")
        if self.kind in ("polygon", "outline") and len(self.points) < 3:
            raise ValueError(f"crown_shape: a {self.kind} needs at least three points")
        return self


class DomeShape(_ShapeBase):
    """Half-spheroid dome: base radius and height, m; number of skin gores."""

    kind: Literal["dome"] = "dome"
    base_radius: float = Field(gt=0.0)
    height: float = Field(gt=0.0)
    gores: int = Field(default=16, ge=3, le=64)


class TubeShape(_ShapeBase):
    """Straight frustum with a flat tip disc: radii and length, m; number of panels."""

    kind: Literal["tube"] = "tube"
    base_radius: float = Field(gt=0.0)
    tip_radius: float = Field(ge=0.0)
    length: float = Field(gt=0.0)
    panels: int = Field(default=4, ge=1, le=64)


class RevolvedShape(_ShapeBase):
    """Profile ``(rho, zeta)`` points (m) revolved about the axis; number of skin gores.

    ``curve`` (project format 15, ADR-0077): the profile as anchors and tangent handles
    (:class:`envelopelab.curves.CurveSpec`, open, base first); when set, ``profile`` is
    kept equal to its anchor points and ``smooth`` is ignored; left out of the data while
    unset."""

    kind: Literal["revolved"] = "revolved"
    profile: list[tuple[float, float]] = Field(min_length=2)
    gores: int = Field(default=12, ge=3, le=64)
    smooth: bool = True
    curve: CurveSpec | None = None

    @model_validator(mode="after")
    def _curve_profile(self) -> RevolvedShape:
        if self.curve is None:
            return self
        if self.curve.closed:
            raise ValueError("curve: a revolved profile is an open curve, base first")
        pts = [(float(a.point[0]), float(a.point[1])) for a in self.curve.anchors]
        if abs(pts[0][1]) > 1e-9 or pts[0][0] <= 0.0:
            raise ValueError("curve: the first anchor lies on the base circle (zeta = 0, rho > 0)")
        if any(r <= 0.0 for r, _z in pts[:-1]) or pts[-1][0] < 0.0:
            raise ValueError("curve: only the last anchor may lie on the axis")
        self.profile = pts
        return self


class MeshShape(_ShapeBase):
    """Closed triangle mesh (m, z out of the envelope) cut into panels.

    The vertices and triangles are stored in the project, so it does not depend on the
    file they came from (``source`` only records its name).
    """

    kind: Literal["mesh"] = "mesh"
    vertices: list[tuple[float, float, float]] = Field(min_length=4)
    triangles: list[tuple[int, int, int]] = Field(min_length=4)
    source: str = ""
    panels: int = Field(default=12, ge=2, le=64)

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> MeshShape:
        # The rows are tuples of numbers, so new lists of the same rows are a full copy;
        # visiting every number of a large mesh took most of the time of an edit.
        memo = {} if memo is None else memo
        for rows in (self.vertices, self.triangles):
            memo[id(rows)] = list(rows)
        return super().__deepcopy__(memo)


ShapeSpec = Annotated[
    DomeShape | TubeShape | RevolvedShape | MeshShape, Field(discriminator="kind")
]


def widest_radius(spec: ShapeSpec, prim: Any = None) -> float:
    """The shape's widest radius seen from above, m: the unit of the plan fractions
    ``cap_across``/``cap_up`` (ADR-0052). For a mesh, its largest distance from the axis;
    otherwise the largest radius of its pointed meridian (without a cap). ``prim``: the
    shape's primitive when already made."""
    prim = to_primitive(spec) if prim is None else prim
    if isinstance(spec, MeshShape):
        return float(prim.widest_radius)
    if isinstance(spec, TubeShape):  # a tube has no cap: its own meridian
        return float(np.max(prim.meridian()[0]))
    return float(np.max(dataclasses.replace(prim, cap_radius=0.0).meridian()[0]))


def crown_view(spec: ShapeSpec, placed: Any = None) -> FloatArray | None:
    """The cap's outline seen from above round where the panels meet, as fractions of the
    shape's widest radius (the units of ``cap_across``/``cap_up``): an (n, 2) array of
    (across, up) from the meeting point, for drawing (None: no cap, or not known yet).

    A footprint outline needs the placed design (``placed``); the others are known from
    ``spec`` alone. Without a crown shape the cap is its circle.
    """
    from envelopelab.features.crown import CrownOutlineError

    prim: Any = to_primitive(spec)
    if not prim.closed_tip or isinstance(spec, TubeShape):
        return None
    widest = widest_radius(spec, prim)
    if widest <= 0.0:
        return None
    if spec.crown_shape is None:
        t = np.linspace(0.0, 2.0 * math.pi, 72, endpoint=False)
        circle: FloatArray = prim.cap_radius * np.column_stack([np.cos(t), np.sin(t)]) / widest
        return circle
    skin = None if placed is None else getattr(placed, "_skin", None)
    if skin is not None and getattr(skin, "_crown", None) is not None:
        outline = skin._crown.outline
    elif skin is not None and getattr(skin, "crown_outline", None) is not None:
        outline = skin.crown_outline
    else:
        try:
            outline = crown_of(spec).outline()
        except CrownOutlineError:
            return None
    out: FloatArray = np.asarray(outline.points, dtype=np.float64) / widest
    return out


def crown_of(spec: ShapeSpec) -> Any:
    """The :class:`~envelopelab.features.crown.CrownShape` of ``spec``'s crown cap (None:
    a circle); a footprint or imported outline is scaled to the cap's diameter."""
    from envelopelab.features.crown import CrownShape

    c = spec.crown_shape
    if c is None:
        return None
    if c.kind == "curve":
        # A curve is the polygon of its densely drawn points (no further smoothing).
        assert c.curve is not None
        from envelopelab.project.overlays import curve_points

        return CrownShape(
            "polygon",
            size=cap_diameter(spec),
            points=tuple((float(a), float(b)) for a, b in curve_points(c.curve)),
        )
    return CrownShape(
        c.kind,
        size=cap_diameter(spec),
        width=c.width,
        length=c.length,
        turn_deg=c.turn_deg,
        points=tuple((float(a), float(b)) for a, b in c.points),
        smooth=c.smooth,
    )


def crown_curve(spec: ShapeSpec, placed: Any = None) -> CurveSpec | None:
    """The cap's present outline as a closed curve of anchors and handles (m, across and
    up from where the panels meet; ADR-0080), drawn as before: a circle or ellipse as
    exact arcs, a polygon by its corners, any other outline fitted within 1 mm. None:
    the shape has no cap, or its footprint outline is not known yet (``placed``, as for
    :func:`crown_view`)."""
    from envelopelab.curves.bezier import rotation_matrix, transform
    from envelopelab.project.overlays import ellipse_curve, points_curve

    d = cap_diameter(spec)
    c = spec.crown_shape
    if not d > 0.0 or isinstance(spec, TubeShape):
        return None
    if c is not None and c.kind == "curve":
        return c.curve
    if c is None:
        return ellipse_curve(d, d)
    if c.kind == "ellipse":
        turned = transform(ellipse_curve(c.width, c.length).path(), rotation_matrix(c.turn_deg))
        return CurveSpec.of(turned, digits=6)
    if c.kind == "polygon" and not c.smooth:
        return points_curve(c.points, closed=True, fit=False)
    view = crown_view(spec, placed)
    if view is None:
        return None
    return points_curve(view * widest_radius(spec), closed=True, fit=True)


def _meeting_point(spec: ShapeSpec, prim: Any) -> Primitive:
    """``prim`` with its cap moved where ``spec``'s relative meeting point says
    (``cap_across``, ``cap_up``; :func:`~envelopelab.features.primitives.
    meeting_point_shift` on the pointed meridian); unchanged without one."""
    from envelopelab.features.primitives import meeting_point_shift

    if spec.crown_shape is not None:
        prim = dataclasses.replace(prim, crown=crown_of(spec))
    if not (spec.cap_across or spec.cap_up):
        out: Primitive = prim
        return out
    rho, zeta = dataclasses.replace(prim, cap_radius=0.0).meridian()
    # The shape's frame turns from up the tape towards the previous gore (b2 = axis x
    # b1), so "towards the next gore" is -b2 there.
    shift, direction = meeting_point_shift(rho, zeta, -spec.cap_across, spec.cap_up)
    moved: Primitive = dataclasses.replace(prim, cap_shift=shift, cap_direction=direction)
    return moved


def meeting_point(spec: ShapeSpec) -> tuple[float, float]:
    """Where ``spec``'s panels meet, seen from above, as plan fractions (across, up) of
    its widest radius (ADR-0052): the relative values when set, else converted from
    ``cap_shift``/``cap_direction_deg`` (0, 0 for a tube or mesh shape)."""
    from envelopelab.features.primitives import meeting_point_plan

    if spec.cap_across or spec.cap_up:
        return float(spec.cap_across), float(spec.cap_up)
    if not spec.cap_shift or not isinstance(spec, DomeShape | RevolvedShape):
        return 0.0, 0.0
    prim: Any = to_primitive(spec)
    rho, zeta = dataclasses.replace(prim, cap_radius=0.0).meridian()
    frame_across, up = meeting_point_plan(
        rho, zeta, spec.cap_shift, math.radians(spec.cap_direction_deg)
    )
    return -frame_across, up  # the frame's across is towards the previous gore


def to_primitive(spec: ShapeSpec) -> Primitive:
    """The primitive of :mod:`envelopelab.features.primitives` a specification describes."""
    from envelopelab.features.primitives import (
        Dome,
        FreeformShape,
        Placement,
        Revolved,
        SplitLine,
        Tube,
    )
    from envelopelab.io.reference_mesh import ReferenceMesh

    pl = spec.placement
    placement = Placement(pl.gore, pl.tape_position, pl.across, pl.lean_deg, pl.lean_toward_deg)
    marks = spec.marks_per_piece
    rc = 0.5 * cap_diameter(spec)
    layout = {
        "seam_offset": math.radians(spec.seam_offset_deg),
        "panel_widths": tuple(float(w) for w in spec.panel_widths),
    }
    # Where the panels meet at the crown (not for mesh shapes, ADR-0049).
    crown: dict[str, object] = {
        "crown_offset": None
        if spec.crown_seam_offset_deg is None
        else math.radians(spec.crown_seam_offset_deg),
        "crown_widths": tuple(float(w) for w in spec.crown_panel_widths),
    }
    cap: dict[str, Any] = {
        "cap_shift": float(spec.cap_shift),
        "cap_direction": math.radians(spec.cap_direction_deg),
    }
    splits = tuple(float(f) for f in spec.splits)
    split_lines = tuple(
        SplitLine(line.kind, tuple(float(f) for f in line.seams)) for line in spec.split_lines
    )
    if isinstance(spec, DomeShape):
        return _meeting_point(
            spec,
            Dome(
                spec.name,
                placement,
                spec.base_radius,
                spec.height,
                spec.gores,
                marks,
                rc,
                splits=splits,
                split_lines=split_lines,
                **layout,  # type: ignore[arg-type]
                **crown,  # type: ignore[arg-type]
                **cap,
            ),
        )
    if isinstance(spec, TubeShape):
        if rc > 0.0:  # a pointed tube cut off where it is as wide as the cap
            length = spec.length * (1.0 - rc / spec.base_radius)
            return Tube(
                spec.name,
                placement,
                spec.base_radius,
                rc,
                length,
                spec.panels,
                marks,
                splits=splits,
                split_lines=split_lines,
                **layout,  # type: ignore[arg-type]
                **crown,  # type: ignore[arg-type]
            )
        return Tube(
            spec.name,
            placement,
            spec.base_radius,
            spec.tip_radius,
            spec.length,
            spec.panels,
            marks,
            splits=splits,
            split_lines=split_lines,
            **layout,  # type: ignore[arg-type]
            **crown,  # type: ignore[arg-type]
        )
    if isinstance(spec, RevolvedShape):
        return _meeting_point(
            spec,
            Revolved(
                spec.name,
                placement,
                tuple((float(r), float(z)) for r, z in spec.profile),
                spec.gores,
                spec.smooth,
                marks,
                rc,
                splits=splits,
                split_lines=split_lines,
                **layout,  # type: ignore[arg-type]
                **crown,  # type: ignore[arg-type]
                **cap,
                curve=None if spec.curve is None else spec.curve.path(),
            ),
        )
    mesh = ReferenceMesh(
        np.asarray(spec.vertices, dtype=np.float64),
        np.asarray(spec.triangles, dtype=np.int64),
        spec.source,
    )
    shape = FreeformShape(
        spec.name,
        placement,
        mesh,
        spec.panels,
        marks,
        rc,
        splits=splits,
        split_lines=split_lines,
        **layout,  # type: ignore[arg-type]
    )
    if spec.crown_shape is not None:
        shape = dataclasses.replace(shape, crown=crown_of(spec))
    if spec.cap_across or spec.cap_up:
        # Where the panels meet, seen from above: the seam line through it (ADR-0052).
        widest = shape.widest_radius
        shape = dataclasses.replace(
            shape, seam_centre=(spec.cap_up * widest, -spec.cap_across * widest)
        )
    return shape


#: Most gores or panels round a shape (the specification's limit).
MAX_PIECES = 64


def split_piece(spec: ShapeSpec, index: int) -> dict[str, Any]:
    r"""The values that split gore or panel ``index`` (0-based) of ``spec`` in two equal
    halves, every other seam staying where it is.

    Piece :math:`k` of relative width :math:`w_k` becomes two of :math:`w_k/2` and the
    count grows by one (``panel_widths`` is written out; equal pieces stay equal in angle
    except the two halves). Piece 1 is centred on the seam turn (:func:`~envelopelab.
    features.primitives.seam_angles`), so splitting it moves the turn back by a quarter
    of its span, :math:`\phi_{off}' = \phi_{off} - \Delta_0/4`, which keeps its first
    seam :math:`\phi_0 = \phi_{off} - \Delta_0/2` in place. The crown's widths and turn
    (when set, ADR-0049) are split the same way.

    Parameters
    ----------
    spec : ShapeSpec
        Shape.
    index : int
        Piece to split, 0-based round the axis.

    Returns
    -------
    dict
        Field values for ``update_shape``: the count (``gores`` or ``panels``),
        ``panel_widths``, and the seam turns and crown widths that change.

    Raises
    ------
    ValueError
        For an index out of range, or a shape at :data:`MAX_PIECES` pieces.
    """
    count = piece_count(spec)
    if not 0 <= index < count:
        raise ValueError(f"no gore or panel {index + 1}: the shape has {count}")
    if count >= MAX_PIECES:
        raise ValueError(f"a shape has at most {MAX_PIECES} gores or panels")

    def halved(widths: list[float]) -> list[float]:
        w = float(widths[index]) / 2.0
        return [float(x) for x in widths[:index]] + [w, w] + [float(x) for x in widths[index + 1 :]]

    def turned(offset: float, widths: list[float]) -> float:
        if index != 0:
            return offset
        span = 360.0 * float(widths[0]) / float(sum(widths))
        return ((offset - span / 4.0 + 180.0) % 360.0) - 180.0

    rim = list(spec.panel_widths) or [1.0] * count
    key = "gores" if isinstance(spec, DomeShape | RevolvedShape) else "panels"
    values: dict[str, Any] = {key: count + 1, "panel_widths": halved(rim)}
    if index == 0:
        values["seam_offset_deg"] = round(turned(spec.seam_offset_deg, rim), 9)
    if spec.crown_panel_widths:
        values["crown_panel_widths"] = halved(list(spec.crown_panel_widths))
    if any(line.kind == "custom" for line in spec.split_lines):
        # The new seam (in the middle of the piece) at the mean of its neighbours' heights.
        lines = [line.model_dump(mode="json") for line in spec.split_lines]
        for line in lines:
            seams = line["seams"]
            if seams:
                mid = 0.5 * (seams[index] + seams[(index + 1) % count])
                line["seams"] = [*seams[: index + 1], round(mid, 4), *seams[index + 1 :]]
        values["split_lines"] = lines
    if spec.crown_seam_offset_deg is not None and index == 0:
        crown = list(spec.crown_panel_widths) or rim
        values["crown_seam_offset_deg"] = round(turned(spec.crown_seam_offset_deg, crown), 9)
    return values


def split_values(
    splits: Sequence[float], lines: Sequence[SplitLineSpec | dict[str, Any]] = ()
) -> dict[str, Any]:
    """Field values for a shape's horizontal splits and the lines they follow (ADR-0070):
    sorted by height together, a custom line's split at the mean of its seam heights, and
    ``split_lines`` empty when every line is a circle.

    Parameters
    ----------
    splits : sequence of float
        Split fractions (of the profile, or of a mesh shape's height).
    lines : sequence of SplitLineSpec or dict
        One line per split (empty or short: circles for the rest).

    Returns
    -------
    dict
        ``{"splits": [...], "split_lines": [...]}``.
    """
    pairs = []
    for i, f in enumerate(splits):
        raw = lines[i] if i < len(lines) else {}
        line = SplitLineSpec.model_validate(raw)
        frac = (
            sum(line.seams) / len(line.seams) if line.kind == "custom" and line.seams else float(f)
        )
        pairs.append((round(frac, 4), line.model_dump(mode="json")))
    pairs.sort(key=lambda p: p[0])
    out_lines = [line for _f, line in pairs]
    if all(line["kind"] == "circle" for line in out_lines):
        out_lines = []
    return {"splits": [f for f, _l in pairs], "split_lines": out_lines}


def moved_split_values(spec: ShapeSpec, index: int, splits: Sequence[float]) -> dict[str, Any]:
    """Field values after split ``index`` moved to ``splits[index]`` (the others as
    given): a custom line's seam heights move with it by the same share, within
    :data:`SPLIT_SEAM_RANGE` (ADR-0070)."""
    lines = [line.model_dump(mode="json") for line in spec.split_lines]
    if index < len(lines) and lines[index]["kind"] == "custom":
        delta = float(splits[index]) - float(spec.splits[index])
        lo, hi = SPLIT_SEAM_RANGE
        lines[index]["seams"] = [
            round(min(max(f + delta, lo), hi), 4) for f in lines[index]["seams"]
        ]
    return split_values(splits, lines)


def resample_seams(seams: Sequence[float], count: int) -> list[float]:
    """A custom split line's seam heights for ``count`` seams (fractions): the heights
    read round the shape as a periodic function of the seam's share of the turn and
    sampled at the new seams, so a line keeps its shape when gores or panels are added or
    removed."""
    vals = np.asarray(seams, dtype=np.float64)
    n = len(vals)
    if n == count or n == 0:
        return [float(v) for v in vals]
    x = np.arange(count) * n / count
    out = np.interp(x, np.arange(n + 1), np.concatenate([vals, vals[:1]]))
    return [round(float(v), 4) for v in out]


def piece_count(spec: ShapeSpec) -> int:
    """Number of gores or panels round a shape's axis."""
    if isinstance(spec, DomeShape | RevolvedShape):
        return spec.gores
    return spec.panels


def pointed(spec: ShapeSpec) -> bool:
    """True when a shape's skin pieces would meet in a point (so a cap can close it)."""
    if isinstance(spec, TubeShape):
        return spec.tip_radius <= 0.0
    if isinstance(spec, RevolvedShape):
        return float(spec.profile[-1][0]) <= 0.0
    return True


def auto_cap_diameter(spec: ShapeSpec) -> float:
    r"""Automatic cap diameter of a pointed shape, m.

    Every one of the M pieces' tops is at least :data:`CAP_PANEL_TOP_WIDTH` wide, so
    :math:`d = M\,w_{top}/\pi` for equal pieces, and
    :math:`d = w_{top} \sum w / (\pi \min w)` for pieces of relative widths :math:`w`
    (the narrowest top is then :math:`w_{top}`), but at most :data:`CAP_MAX_FRACTION` of
    the base diameter (both assumed). Rounded to 1 mm.
    """
    if spec.panel_widths:
        w = spec.panel_widths
        d = CAP_PANEL_TOP_WIDTH * sum(w) / (math.pi * min(w))
    else:
        d = piece_count(spec) * CAP_PANEL_TOP_WIDTH / math.pi
    d = min(d, CAP_MAX_FRACTION * 2.0 * base_radius(spec))
    return round(d, 3)


def cap_diameter(spec: ShapeSpec) -> float:
    """Diameter of the cap that closes a shape's top, m (0: none).

    ``spec.cap_diameter`` when set, otherwise :func:`auto_cap_diameter`; always 0 for a
    shape that does not come to a point (a tube with a tip disc, a profile ending off the
    axis).
    """
    if not pointed(spec):
        return 0.0
    if spec.cap_diameter is not None:
        return float(spec.cap_diameter)
    return auto_cap_diameter(spec)


def shape_design(
    spec: ShapeSpec, surface: EnvelopeSurface, seam_clearance: float | None = None
) -> PrimitiveDesign:
    """Place a shape on an envelope and derive its attachment and cutting pattern.

    ``seam_clearance`` is the least distance from a feed hole's edge to a seam of its
    envelope panel, m (:func:`feed_hole_clearance`; None: the library default).

    Raises
    ------
    PrimitiveError
        When the shape does not fit (the message says why).
    """
    from envelopelab.features.primitives import (
        FEED_HOLE_SEAM_CLEARANCE,
        PrimitiveError,
        design_primitive,
    )

    holes = []
    length = surface.profile.meridian_length
    for i, h in enumerate(spec.feed_holes):
        s, theta = hole_position(spec.placement, h, surface)
        if not 0.0 < s < length:
            raise PrimitiveError(
                f"{spec.name}: feed hole {i + 1} ({h.up:+.3f} m up the tape from the base "
                "point) is off the envelope"
            )
        holes.append((s, theta, h.radius))
    return design_primitive(
        to_primitive(spec),
        surface,
        seam_allowance=spec.seam_allowance,
        feed_hole_radius=spec.feed_hole_radius,
        feed_holes=holes,
        seam_clearance=FEED_HOLE_SEAM_CLEARANCE if seam_clearance is None else seam_clearance,
    )


def shape_preview(spec: ShapeSpec, surface: EnvelopeSurface) -> PrimitiveDesign:
    """A shape's skin on the envelope for drawing while it is edited
    (:func:`envelopelab.features.primitives.preview_primitive`; not a design result).

    Raises
    ------
    PrimitiveError
        When the shape does not fit.
    """
    from envelopelab.features.primitives import preview_primitive

    return preview_primitive(to_primitive(spec), surface)


def hole_position(
    placement: ShapePlacement, hole: FeedHole, surface: EnvelopeSurface
) -> tuple[float, float]:
    r"""Envelope position of a feed hole's centre: tape position (m) and azimuth (rad).

    .. math:: s = s_0 + \Delta_{up}, \qquad \theta = \theta_0 + \Delta_{across} / r(s)

    with :math:`(s_0, \theta_0)` the base point and :math:`r(s)` the tape's radius at
    the hole, so ``across`` is a distance along the parallel through the hole (ADR-0071).
    """
    s = float(placement.tape_position) + float(hole.up)
    theta0 = surface.theta_at(placement.gore, placement.across)
    r = float(surface.radius_height(np.array([s]))[0][0])
    return s, theta0 + (float(hole.across) / r if r > 1e-9 else 0.0)


def relative_hole(
    placement: ShapePlacement,
    surface: EnvelopeSurface,
    tape_position: float,
    theta: float,
    radius: float,
) -> FeedHole:
    """The feed hole whose centre is at tape position ``tape_position`` (m) and azimuth
    ``theta`` (rad), placed from the base point (the inverse of :func:`hole_position`)."""
    s = float(tape_position)
    theta0 = surface.theta_at(placement.gore, placement.across)
    turn = (float(theta) - theta0 + math.pi) % (2.0 * math.pi) - math.pi
    r = float(surface.radius_height(np.array([s]))[0][0])
    return FeedHole(
        across=round(r * turn, 6), up=round(s - placement.tape_position, 6), radius=radius
    )


def feed_hole_clearance(design: DesignDocument, patterns: PatternSet) -> float:
    r"""Least distance from a feed hole's finished edge to a seam of its panel, m.

    The hole's hem band (the hole tape's width) and the widest seam allowance of the rows
    (the fell beside the seam) must fit side by side:
    :math:`c = w_{hole\,tape} + \max_{rows} a_{row}` (source: design values; the rule is
    assumed).
    """
    from envelopelab.project.gore_design import row_allowance

    rows = [r.letter for r in design.gores.panel_rows] if design.gores is not None else []
    allowance = max((row_allowance(design, patterns, r) for r in rows), default=0.0)
    return float(design.tapes.hole.width + allowance)


def clear_feed_holes(
    spec: ShapeSpec,
    surface: EnvelopeSurface,
    clearance: float,
    placed: PrimitiveDesign | None = None,
) -> tuple[ShapeSpec, list[str]]:
    """Move a shape's extra feed holes clear of the seams of their panels.

    Every extra feed hole closer than ``clearance`` to a seam moves to the nearest position
    in its panel that is clear of the seams and inside the footprint
    (:func:`envelopelab.features.primitives.clear_feed_hole`). The hole under the base
    point moves with the shape, so it is only reported. ``placed`` is the shape already
    placed on ``surface`` from ``spec`` (placed here when None).

    Returns
    -------
    (ShapeSpec, list of str)
        The shape with its holes moved (unchanged when none needed moving), and what was
        done or could not be done.
    """
    from envelopelab.features.primitives import clear_feed_hole, feed_hole_seam_clearance

    if placed is None:
        placed = shape_design(spec, surface, clearance)
    notes: list[str] = []
    holes = list(spec.feed_holes)
    for i, (hole, mark) in enumerate(zip(spec.feed_holes, placed.extra_feed_holes, strict=True)):
        if feed_hole_seam_clearance(surface, mark.row, mark.centre_xy, mark.radius) >= clearance:
            continue
        s0, theta = hole_position(spec.placement, hole, surface)
        found = clear_feed_hole(placed, s0, theta, hole.radius, clearance)
        where = f"{spec.name}: feed hole in gore {mark.gore} row {mark.row}"
        if found is None:
            notes.append(f"{where} cannot be moved clear of the seams inside its panel")
            continue
        s, th = found
        new = relative_hole(spec.placement, surface, s, th, hole.radius)
        holes[i] = new
        notes.append(
            f"{where} moved clear of the seams (from the base point: up {hole.up:+.3f} -> "
            f"{new.up:+.3f} m, across {hole.across:+.3f} -> {new.across:+.3f} m)"
        )
    if spec.feed_hole_radius is not None and placed.feed_hole is not None:
        centre = placed.feed_hole
        c = feed_hole_seam_clearance(surface, centre.row, centre.centre_xy, centre.radius)
        if c < clearance:
            notes.append(
                f"{spec.name}: the feed hole under the base point is {c * 1000:.0f} mm from a "
                "seam; move the shape or make that hole smaller"
            )
    return spec.model_copy(update={"feed_holes": holes}), notes


def envelope_surface(
    design: DesignDocument, patterns: PatternSet, rows: list[Any] | None = None
) -> EnvelopeSurface:
    """The envelope shapes are placed on (the design's load-tape surface); ``rows``: its
    panel rows when already made."""
    from envelopelab.features.primitives import EnvelopeSurface

    return EnvelopeSurface.from_design(design, patterns, rows)


def default_shape(kind: ShapeKind, design: DesignDocument, name: str) -> ShapeSpec:
    """A sensible new shape of ``kind`` for a design (sized from its envelope).

    The base sits on gore 1, a third of the way up the tape from the mouth; sizes are a
    small fraction of the envelope's largest radius.

    Raises
    ------
    ValueError
        For a mesh (it needs a file) or a design without gores.
    """
    from envelopelab.project.gore_design import design_profile

    if design.gores is None:
        raise ValueError("special shapes are placed on a standard-gore design")
    profile = design_profile(design)
    radius = float(profile.r.max())
    placement = ShapePlacement(gore=1, tape_position=round(0.45 * profile.meridian_length, 3))
    size = round(max(0.06 * radius, 0.05), 3)
    if kind == "dome":
        return DomeShape(name=name, placement=placement, base_radius=size, height=size)
    if kind == "tube":
        return TubeShape(
            name=name,
            placement=placement,
            base_radius=size,
            tip_radius=round(0.4 * size, 3),
            length=round(2.5 * size, 3),
        )
    if kind == "revolved":
        a = size
        profile_pts = [
            (round(a * math.cos(t), 4), round(1.2 * a * math.sin(t), 4))
            for t in np.linspace(0.0, 0.5 * math.pi, 7)[:-1]
        ] + [(0.0, round(1.2 * a, 4))]
        return RevolvedShape(name=name, placement=placement, profile=profile_pts)
    raise ValueError("a mesh shape is made from a mesh file (import_mesh_shape)")


def mesh_shape(
    name: str,
    vertices: np.ndarray,
    triangles: np.ndarray,
    placement: ShapePlacement,
    source: str = "",
    panels: int = 12,
) -> MeshShape:
    """A mesh shape from vertex (m, z out of the envelope) and triangle arrays."""
    return MeshShape(
        name=name,
        placement=placement,
        vertices=[tuple(float(c) for c in v) for v in np.asarray(vertices)],  # type: ignore[misc]
        triangles=[tuple(int(i) for i in t) for t in np.asarray(triangles)],  # type: ignore[misc]
        source=source,
        panels=panels,
    )


def host_row(placed: PrimitiveDesign) -> str:
    """Label of the envelope row the shape's base point sits in."""
    for row in placed.surface.rows:
        if row.s_bottom <= placed.base_s <= row.s_top:
            return row.label
    return placed.surface.rows[-1].label


def shape_fabrics(
    spec: ShapeSpec, design: DesignDocument, patterns: PatternSet, placed: PrimitiveDesign
) -> tuple[str, str]:
    """Fabric ids of the envelope under the shape and of the shape's skin.

    The envelope fabric is the one of the row the base point sits in; the skin uses
    ``spec.fabric`` or, when that is None, the same fabric.
    """
    from envelopelab.project.gore_design import row_zone

    zone = row_zone(design, patterns, host_row(placed))
    host = design.zones.get(zone) or next(iter(design.zones.values()), "")
    return host, spec.fabric or host


def placement_at(
    surface: EnvelopeSurface, point: FloatArray, current: ShapePlacement
) -> ShapePlacement:
    """The placement whose base point is the envelope point nearest ``point``.

    Used to drag a shape over the envelope: gore, tape position and position across the
    gore follow the point; the lean of ``current`` is kept.

    Parameters
    ----------
    surface : EnvelopeSurface
        Envelope (:func:`envelope_surface`).
    point : ndarray, shape (3,)
        A point on or near the envelope, m (e.g. picked on the 3D view's design surface).
    current : ShapePlacement
        Placement being changed (its lean is kept).

    Returns
    -------
    ShapePlacement
        Gore from 1, tape position (m) kept 1 mm inside the tape's ends, across in
        [-0.5, 0.5], rounded to 0.1 mm and 1e-4 of the gore width.
    """
    s, theta, _ = surface.locate(np.asarray(point, dtype=np.float64).reshape(1, 3))
    length = float(surface.profile.meridian_length)
    tape = min(max(float(s[0]), DRAG_MARGIN), length - DRAG_MARGIN)
    g = float(surface.gore_position(theta)[0])
    cell = min(int(math.floor(g)), surface.gore_count - 1)
    across = min(max(g - cell - 0.5, -0.5), 0.5)
    return current.model_copy(
        update={"gore": cell + 1, "tape_position": round(tape, 4), "across": round(across, 4)}
    )


def base_radius(spec: ShapeSpec) -> float:
    """Radius of the circle a shape stands on, m (for a mesh: its largest radius)."""
    if isinstance(spec, DomeShape | TubeShape):
        return float(spec.base_radius)
    if isinstance(spec, RevolvedShape):
        return float(spec.profile[0][0])
    v = np.asarray(spec.vertices, dtype=np.float64)
    return float(np.hypot(v[:, 0], v[:, 1]).max())


def mesh_size(spec: MeshShape) -> tuple[float, float, float]:
    """Size of a mesh shape in its own frame, m.

    Parameters
    ----------
    spec : MeshShape
        The shape (vertices in m, :math:`x` up the tape, :math:`y` across the gores,
        :math:`z` out of the envelope, origin at the base point).

    Returns
    -------
    tuple of float
        Length up the tape (extent in :math:`x`), width across the gores (extent in
        :math:`y`) and height above the base point (largest :math:`z`), m.
    """
    v = np.asarray(spec.vertices, dtype=np.float64)
    extent = v.max(axis=0) - v.min(axis=0)
    return float(extent[0]), float(extent[1]), float(v[:, 2].max())


def scaled_mesh_vertices(
    vertices: FloatArray, along: float, across: float, height: float
) -> FloatArray:
    """A mesh's vertices scaled about the base point (the frame's origin).

    Each coordinate is multiplied by its factor, :math:`x' = s_x x`, :math:`y' = s_y y`,
    :math:`z' = s_z z`, so the base point stays on the envelope and the part sunk below
    :math:`z = 0` (cut away at the envelope) scales with the rest. A non-uniform scale
    changes the shape, not only its size; the cut pieces are flattened again from it.

    Parameters
    ----------
    vertices : ndarray of shape (n, 3)
        Vertices in the shape's frame, m.
    along, across, height : float
        Scale factors up the tape (:math:`x`), across the gores (:math:`y`) and out of
        the envelope (:math:`z`), dimensionless, each finite and positive.

    Returns
    -------
    ndarray of shape (n, 3)
        Scaled vertices, m.

    Raises
    ------
    ValueError
        For a factor that is not finite and positive.
    """
    factors = np.array([along, across, height], dtype=np.float64)
    if not np.all(np.isfinite(factors)) or np.any(factors <= 0.0):
        raise ValueError("scale factors must be finite and positive")
    out: FloatArray = np.asarray(vertices, dtype=np.float64) * factors
    return out


def footprint_preview(
    surface: EnvelopeSurface, placement: ShapePlacement, radius: float, samples: int = 64
) -> FloatArray:
    """Approximate footprint ring of a shape at ``placement``, on the envelope, m.

    A circle of ``radius`` round the base point in the tangent plane, moved onto the
    envelope surface. It ignores the lean and the shape's own footprint search
    (:func:`shape_design`), so it is only a drag preview, never a pattern.

    Parameters
    ----------
    surface : EnvelopeSurface
        Envelope.
    placement : ShapePlacement
        Base point (lean ignored).
    radius : float
        Circle radius, m (:func:`base_radius`).
    samples : int
        Points round the ring.

    Returns
    -------
    ndarray, shape (samples + 1, 3)
        Closed ring (first point repeated), m.
    """
    s0 = placement.tape_position
    theta0 = surface.theta_at(placement.gore, placement.across)
    centre = surface.point(np.array([s0]), np.array([theta0]))[0]
    e_hoop, e_up, _ = surface.frame(s0, theta0)
    a = np.linspace(0.0, 2.0 * math.pi, samples + 1)
    ring = centre + radius * (np.outer(np.cos(a), e_hoop) + np.outer(np.sin(a), e_up))
    s, theta, _ = surface.locate(ring)
    length = float(surface.profile.meridian_length)
    out: FloatArray = surface.point(np.clip(s, 0.0, length), theta)
    return out


def display_offset(design: DesignDocument, placed: PrimitiveDesign) -> FloatArray:
    """Shift that puts a placed shape on the display surface, m, shape (3,).

    Shapes are placed and simulated on the surface of revolution through the tapes
    (:class:`~envelopelab.features.primitives.EnvelopeSurface`). The 3D view draws the
    envelope with its lobes or raised crests (:func:`~envelopelab.project.gore_design.
    display_surface`), so each shape is moved by the gap at its base point to sit on it.
    Display only: no shape geometry or result changes.
    """
    from envelopelab.project.gore_design import display_points

    s = np.array([placed.base_s])
    theta = np.array([placed.base_theta])
    on_display = display_points(design, s, theta)[0]
    on_revolution = placed.surface.point(s, theta)[0]
    return np.asarray(on_display - on_revolution, dtype=np.float64)


def display_motion(
    design: DesignDocument, placed: PrimitiveDesign, placement: ShapePlacement
) -> FloatArray | None:
    r"""Rigid motion that carries a drawn shape to another placement, 4 x 4 (m).

    With :math:`F = [b_1\ b_2\ a]` the shape's frame (up the tape, across it, along its
    axis) and :math:`p` its base point on the display surface (:func:`display_offset`), a
    drawn point :math:`x` goes to

    .. math:: x' = R\,(x - p_0) + p_1, \qquad R = F_1 F_0^T

    Display only (ADR-0089): the views show it from the moment a shape is moved until it
    is placed there. The skin and its footprint are the ones of the old place, so its edge
    may stand off or dip into the envelope by the change of curvature between the two.

    Parameters
    ----------
    design : DesignDocument
        Standard-gore design the shape sits on.
    placed : PrimitiveDesign
        The shape as drawn, m.
    placement : ShapePlacement
        Where it goes (m, deg).

    Returns
    -------
    ndarray, shape (4, 4), or None
        Homogeneous transform of display points, m; None when the placement is unchanged
        or off the envelope.
    """
    from envelopelab.features.primitives import Placement, _axis_frame
    from envelopelab.project.gore_design import display_points

    old = placed.primitive.placement
    new = Placement(
        placement.gore,
        placement.tape_position,
        placement.across,
        placement.lean_deg,
        placement.lean_toward_deg,
    )
    surface = placed.surface
    s = new.tape_position
    if new == old or not 1 <= new.gore <= surface.gore_count:
        return None
    if not 0.0 < s < surface.profile.meridian_length:
        return None
    theta = surface.theta_at(new.gore, new.across)
    _base, axis, b1, b2 = _axis_frame(surface, new, s, theta)
    turn = np.column_stack([b1, b2, axis]) @ np.vstack([placed.b1, placed.b2, placed.axis])
    start = placed.base_point + display_offset(design, placed)
    end = display_points(design, np.array([s]), np.array([theta]))[0]
    out = np.eye(4)
    out[:3, :3] = turn
    out[:3, 3] = end - turn @ start
    return out


def drag_motion(
    design: DesignDocument,
    placed: PrimitiveDesign,
    drawn_at: ShapePlacement,
    placement: ShapePlacement,
) -> FloatArray:
    """Rigid motion that carries a shape as it is drawn at ``drawn_at`` (itself moved
    there by :func:`display_motion` while it waits to be placed) to ``placement``.

    Parameters
    ----------
    design : DesignDocument
        Standard-gore design the shape sits on.
    placed : PrimitiveDesign
        The shape as last placed, m.
    drawn_at, placement : ShapePlacement
        Where it is drawn, and where it goes (m, deg).

    Returns
    -------
    ndarray, shape (4, 4)
        Homogeneous transform of display points, m (the identity for no change).
    """
    there = display_motion(design, placed, placement)
    here = display_motion(design, placed, drawn_at)
    out = np.eye(4) if there is None else there
    return out if here is None else np.asarray(out @ np.linalg.inv(here), dtype=np.float64)


def moved_points(motion: FloatArray, points: FloatArray) -> FloatArray:
    """``points`` (n x 3, m) carried by the 4 x 4 ``motion`` (:func:`display_motion`), m."""
    pts = np.asarray(points, dtype=np.float64)
    return np.asarray(pts @ motion[:3, :3].T + motion[:3, 3], dtype=np.float64)


def feed_hole_rings(
    design: DesignDocument, placed: PrimitiveDesign, points: int = 33
) -> list[FloatArray]:
    """Every feed hole of a placed shape as a ring on the display surface, m.

    A hole's centre is given in the chart round the base point (hoop arc, tape arc,
    ``FeedHoleMark.chart_xy``); its circle is drawn in that chart, which is the envelope
    near the base point to first order.
    """
    from envelopelab.project.gore_design import display_points

    r0, _ = placed.surface.radius_height(np.array([placed.base_s]))
    radius = max(float(r0[0]), 1e-9)
    t = np.linspace(0.0, 2.0 * math.pi, points)
    rings = []
    for hole in placed.feed_holes:
        cx, cy = hole.chart_xy
        s = placed.base_s + cy + hole.radius * np.sin(t)
        theta = placed.base_theta + (cx + hole.radius * np.cos(t)) / radius
        rings.append(display_points(design, s, theta))
    return rings
