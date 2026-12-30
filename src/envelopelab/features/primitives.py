r"""Parametric special-shape primitives on a standard-gore envelope.

A primitive (a dome, a tube or a revolved profile) is placed on the envelope designed by
the gore editor; a shape modelled as a mesh is placed the same way
(:class:`FreeformShape`, :mod:`envelopelab.features.freeform`).
This module derives everything a builder needs to make it from that placement alone:

* the **footprint**: the line where the primitive's skin meets the envelope, and its
  run across every host panel (gore and row) in that panel's own pattern coordinates,
  so it can be marked on the cut panels (:class:`AttachmentLine`);
* numbered **match marks** on the footprint and on the skin's rim (:class:`MatchMark`);
* the **cutting pattern** of the skin: finished and cut outlines of every gore or panel
  (:class:`CutPiece`);
* **checks** on that pattern: rim length against the footprint, the two sides of every
  skin seam, flattening distortion (:class:`DesignCheck`);
* an :class:`~envelopelab.features.builder.AppendageSpec` whose skin rests in the as-cut
  panel shapes (:func:`primitive_appendage`), so the preview solver and CalculiX predict
  how the sewn feature takes shape under pressure.

Envelope surface
----------------
The host is the surface of revolution of the design's meridian (the load-tape line)
:math:`(r(s), z(s))`, :math:`s` the tape arc length from the mouth:

.. math:: \mathbf{X}(s, \theta) = (r\cos\theta,\ r\sin\theta,\ z), \qquad
          \mathbf{n} = (z'\cos\theta,\ z'\sin\theta,\ -r')

Gore :math:`k` (numbered from 1) spans :math:`\theta \in [(k-1), k)\,2\pi/N`. A point at
fraction :math:`\tau \in [-\tfrac12, \tfrac12]` across gore :math:`k` from its centreline
sits at :math:`x = 2\tau w(s)`, :math:`y = s - s_{row}` in the panel pattern of that
gore's row, with :math:`w(s)` the flat gore half-width of the design's width model. This
is exact on the centreline and on the load tapes; across a lobe of a lofted gore the
mark is placed proportionally to the flat width (the lobe bulge between tapes is not
part of the host surface here).

Primitive skin
--------------
Each primitive has an axis :math:`\mathbf{a}` through the base point
:math:`\mathbf{P}_0 = \mathbf{X}(s_0, \theta_0)`, the outward normal tilted by the lean
:math:`\lambda` towards the azimuth :math:`\psi` in the tangent plane
(:math:`\psi = 0` up the tape towards the crown, :math:`90^\circ` towards the next gore):

.. math:: \mathbf{a} = \cos\lambda\,\mathbf{n} + \sin\lambda
          (\cos\psi\,\mathbf{e}_s + \sin\psi\,\mathbf{e}_\theta)

and a meridian :math:`(\rho(\sigma), \zeta(\sigma))` revolved about it, :math:`\sigma` its
arc length from the base circle (:math:`\zeta = 0`) to the tip. Around the axis, the angle
:math:`\phi` starts at :math:`\mathbf{b}_1` (the up-tape direction made normal to
:math:`\mathbf{a}`) and turns towards :math:`\mathbf{b}_2 = \mathbf{a}\times\mathbf{b}_1`:

.. math:: \mathbf{S}(\sigma, \phi) = \mathbf{P}_0 + \rho(\sigma)(\cos\phi\,\mathbf{b}_1
          + \sin\phi\,\mathbf{b}_2) + \zeta(\sigma)\,\mathbf{a}

* **Dome**: a half spheroid of base radius :math:`a` and height :math:`h`,
  :math:`\rho = a\cos\omega,\ \zeta = h\sin\omega`; a blister, lobe or ear.
* **Tube**: a straight frustum from base radius :math:`r_b` to tip radius :math:`r_t`
  over the axial length :math:`L`, closed by a flat tip disc; a horn, nose or mast.
* **Revolved**: any meridian given as points (spline or straight segments), closed by an
  apex or a flat tip disc; a nose, bulb, onion, ball or flared horn. Its gores are
  flattened like a dome's.

Below the base circle each skin meridian is continued along its base tangent (a dome's
wall drops straight down the axis, a tube's generator continues; a profile that flares
outward at its base drops straight down the axis too) until it meets the envelope; the
footprint point on meridian :math:`\phi` is the last crossing of
:math:`\mathbf{S}(\cdot, \phi)` from inside to outside the envelope (signed distance to
the meridian curve, bisection to :data:`ROOT_TOLERANCE`). The skin therefore always
reaches the envelope, also when a leaned base circle dips below it.

Cutting pattern
---------------
The skin is divided by meridians :math:`\phi_j = 2\pi j/M - \pi/M` into :math:`M` pieces
(piece 1 is centred on :math:`\phi = 0`). Writing each meridian from its footprint point
to the tip with :math:`t \in [0, 1]`:

* **Tube panels are exact developments.** A cone of half-angle :math:`\gamma`
  (:math:`\sin\gamma = (r_b - r_t)/\ell`) unrolls about its apex with polar radius equal to
  the slant distance from the apex and polar angle :math:`\alpha = \phi\sin\gamma`; a
  cylinder unrolls to :math:`x = r_b\phi`. Every length and angle is kept.
* **Dome gores are classic gores with true-length seams.** The gore centreline is laid
  straight with its true length, :math:`y(t)`, and every parallel :math:`t` = const
  straight across it with its true arc length from the centreline, :math:`x(t, \phi)`
  [Pagon]_. That makes the flat seam edges longer than the seams of the doubly curved
  gore, so the gore is then sheared and stretched along its length,

  .. math:: x' = x + \kappa y, \qquad y' = (1 + \alpha)\,y,

  with :math:`\alpha, \kappa` chosen so that both seam edges have their true 3D length:
  the two sides of every skin seam match, the rim stays straight and the apex stays one
  point. The cloth that cannot follow a doubly curved surface ends up spread over the
  gore; the ``area distortion`` check reports it, and more gores reduce it (about
  :math:`1/M^2`).

Valid range
-----------
The footprint must stay on the convex part of the envelope between the mouth and the
crown, and be star-shaped about the base point (every skin meridian crosses the
envelope once on its way out); bases larger than about a quarter of the local envelope
radius, or leans that make the skin touch the envelope again, are rejected.

References
----------
.. [Struik] D. J. Struik, *Lectures on Classical Differential Geometry*, 2nd ed., Dover
   (1988), sec. 2-1 and 2-8 (surfaces of revolution; developable cones and cylinders).
.. [Pagon] W. W. Pagon, "Gore patterns for balloons and airship envelopes", in
   *Scientific Ballooning Handbook*, NCAR TN-99 (1975), sec. 7 (gore flattening by
   centreline and parallel arc lengths).
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, cast

import numpy as np
from scipy.spatial import cKDTree

from envelopelab.curves import BezierPath
from envelopelab.features.builder import (
    AppendageSpec,
    ChartHole,
    DesignedSkin,
    FeatureBuildError,
    HostSurface,
    HostTape,
    PressureSpec,
    RimTapeSpec,
    _mesh_disc,
)
from envelopelab.features.crown import CrownOutline, CrownOutlineError, CrownShape
from envelopelab.geometry.gore import (
    GoreWidthModel,
    MeridianProfile,
    bowed_seam,
    gore_half_widths,
    polygon_area,
)
from envelopelab.geometry.polygon import offset_polygon, points_in_polygon
from envelopelab.io.reference_mesh import ReferenceMesh
from envelopelab.materials.membrane import TapeMaterial
from envelopelab.solvers.membrane import FloatArray, IntArray

if TYPE_CHECKING:
    from envelopelab.design.model import DesignDocument
    from envelopelab.project.model import PatternSet

PrimitiveKind = Literal["dome", "tube", "revolved", "mesh"]
CheckSeverity = Literal["info", "warning", "error"]

ROOT_TOLERANCE = 1e-7
"""Bisection tolerance of a footprint point along its skin meridian, m (source: assumed)."""

FOOTPRINT_GRID = 241
"""Path samples per skin meridian that bracket the footprint crossing before bisection
(about 1 % of the path; a second crossing finer than that is not detected)."""

FOOTPRINT_CURVE_SAMPLES = 256
"""Samples of the designed footprint per skin piece given to the sub-model
(:attr:`~envelopelab.features.builder.AppendageSpec.footprint_curve`): its chord sagitta
is microns for usual shapes (source: assumed)."""

MARK_EASE_SAMPLES = 48
"""Integration steps per match-mark interval when measuring the attachment ease
(:func:`_even_marks`; a few mm per step for usual mark spacings)."""

FEED_HOLE_SEAM_CLEARANCE = 0.05
"""Default least distance from a feed hole's finished edge to a seam of its panel, m: room
for the hole's hem band and the seam's fell side by side (source: assumed; a project uses
its own hole-tape width and seam allowance, :func:`envelopelab.project.shapes.
feed_hole_clearance`)."""

DEFAULT_TOLERANCE = 0.003
"""Default length tolerance of the pattern checks, m (AGENTS.md sewn-edge default, 3 mm;
source: assumed)."""

AREA_DISTORTION_LIMIT = 0.01
"""Largest relative difference between a piece's flat and 3D area before the pattern is
flagged (dimensionless; source: assumed)."""


SEAM_FLATTENING_LIMIT = 0.02
"""Largest relative difference between a flat seam edge and the designed seam before the
pattern is flagged (dimensionless; source: assumed)."""


_Entry = tuple[tuple[Any, ...], float, float]
"""A boundary node of a cut piece: (shared-node key, t, phi)."""


class PrimitiveError(ValueError):
    """A primitive that cannot be placed or flattened on its envelope."""


# --------------------------------------------------------------------------------------
# Envelope surface
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RowBand:
    """A horizontal panel row: label and finished tape positions (m) of its seams.

    A row of a flat-chord gore also carries its panel geometry, so points on the envelope
    map onto the cut panel (:func:`_panel_xy`): ``rise`` (corner height, m), the corner
    half-widths ``half_bottom`` and ``half_top`` (m) and the seam bows (m, outward;
    :class:`~envelopelab.geometry.gore.PanelRow`). ``rise`` is None for a lobe gore.
    """

    label: str
    s_bottom: float
    s_top: float
    rise: float | None = None
    half_bottom: float = 0.0
    half_top: float = 0.0
    bow_bottom: float = 0.0
    bow_top: float = 0.0


class EnvelopeSurface:
    """The standard-gore envelope as a surface of revolution (see module docstring).

    Parameters
    ----------
    profile : MeridianProfile
        Load-tape meridian, m (dense polyline).
    gore_count : int
        Number of gores N.
    width_model : GoreWidthModel, optional
        Flat gore width model (default: small bulge with ``gore_count`` gores).
    rows : sequence of RowBand, optional
        Panel rows from the mouth up (default: one row ``"A"`` over the whole tape).
    """

    def __init__(
        self,
        profile: MeridianProfile,
        gore_count: int,
        width_model: GoreWidthModel | None = None,
        rows: Sequence[RowBand] = (),
    ) -> None:
        if gore_count < 3:
            raise PrimitiveError("an envelope needs at least 3 gores")
        self.profile = profile
        self.gore_count = int(gore_count)
        self.width_model = width_model or GoreWidthModel(n_gores=gore_count)
        length = profile.meridian_length
        self.rows: tuple[RowBand, ...] = tuple(rows) or (RowBand("A", 0.0, length),)
        s, r, z = profile.s, profile.r, profile.z
        dr, dz = np.gradient(r, s), np.gradient(z, s)
        norm = np.hypot(dr, dz)
        self._dr, self._dz = dr / norm, dz / norm
        self._tree = cKDTree(np.column_stack([r, z]))
        seg = np.column_stack([np.diff(r), np.diff(z)])
        self._seg_len = np.hypot(seg[:, 0], seg[:, 1])
        self._seg_dir = seg / self._seg_len[:, None]

    @classmethod
    def from_design(
        cls,
        design: DesignDocument,
        patterns: PatternSet | None = None,
        rows: Sequence[Any] | None = None,
    ) -> EnvelopeSurface:
        """Envelope of a standard-gore design (profile, gore count, loft and rows).

        Parameters
        ----------
        design : DesignDocument
            Standard-gore design, m.
        patterns : PatternSet, optional
            Row annotations (allowance overrides do not move the finished rows).
        rows : sequence of PanelRow, optional
            The design's :func:`~envelopelab.project.gore_design.panel_rows`, when already
            made.

        Returns
        -------
        EnvelopeSurface
            Surface with the design's panel rows.
        """
        from envelopelab.project.gore_design import (
            design_profile,
            design_width_model,
            panel_rows,
        )
        from envelopelab.project.model import PatternSet

        if design.gores is None:
            raise PrimitiveError("primitives are placed on a standard-gore design")
        profile = design_profile(design)
        if rows is None:
            rows = panel_rows(design, patterns or PatternSet(), profile)
        flat = design.gores.construction == "flat_chord"
        return cls(
            profile,
            design.gores.count,
            design_width_model(design),
            [
                RowBand(
                    r.label,
                    r.s_bottom,
                    r.s_top,
                    rise=r.corner_height if flat else None,
                    half_bottom=r.bottom_width / 2.0,
                    half_top=r.top_width / 2.0,
                    bow_bottom=r.bottom_bow,
                    bow_top=r.top_bow,
                )
                for r in rows
            ],
        )

    @property
    def gore_angle(self) -> float:
        """Azimuth spanned by one gore, rad."""
        return 2.0 * math.pi / self.gore_count

    def radius_height(self, s: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Tape radius and height at tape positions ``s`` (m), m."""
        p = self.profile
        return np.interp(s, p.s, p.r), np.interp(s, p.s, p.z)

    def point(self, s: FloatArray, theta: FloatArray) -> FloatArray:
        """3D points :math:`\\mathbf{X}(s, \\theta)` (m, rad), m, shape (n, 3)."""
        s, theta = np.broadcast_arrays(np.asarray(s, float), np.asarray(theta, float))
        r, z = self.radius_height(s.ravel())
        th = theta.ravel()
        return np.column_stack([r * np.cos(th), r * np.sin(th), z])

    def frame(self, s: float, theta: float) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Unit hoop tangent, up-tape tangent and outward normal at one point."""
        dr = float(np.interp(s, self.profile.s, self._dr))
        dz = float(np.interp(s, self.profile.s, self._dz))
        c, si = math.cos(theta), math.sin(theta)
        e_hoop = np.array([-si, c, 0.0])
        e_up = np.array([dr * c, dr * si, dz])
        e_up /= np.linalg.norm(e_up)
        normal = np.cross(e_hoop, e_up)
        return e_hoop, e_up, normal / np.linalg.norm(normal)

    def locate(self, points: FloatArray) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Closest tape position, azimuth and signed distance of 3D points.

        Parameters
        ----------
        points : ndarray, shape (n, 3)
            Points, m.

        Returns
        -------
        s : ndarray
            Tape position of the closest surface point, m.
        theta : ndarray
            Azimuth, rad, in :math:`[0, 2\\pi)`.
        distance : ndarray
            Signed distance from the surface, m, positive outside the envelope.
        """
        p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
        q = np.column_stack([np.hypot(p[:, 0], p[:, 1]), p[:, 2]])
        theta = np.mod(np.arctan2(p[:, 1], p[:, 0]), 2.0 * math.pi)
        _, k = self._tree.query(q)
        n_seg = len(self._seg_len)
        best_d = np.full(len(q), np.inf)
        best_s = np.zeros(len(q))
        best_sd = np.zeros(len(q))
        prof = self.profile
        for offset in (-1, 0):
            i = np.clip(k + offset, 0, n_seg - 1)
            a = np.column_stack([prof.r[i], prof.z[i]])
            d = self._seg_dir[i]
            t = np.clip(np.einsum("ij,ij->i", q - a, d), 0.0, self._seg_len[i])
            proj = a + t[:, None] * d
            rel = q - proj
            dist = np.hypot(rel[:, 0], rel[:, 1])
            # Outward normal of a mouth-to-crown segment (dr, dz) is (dz, -dr).
            sd = rel[:, 0] * d[:, 1] - rel[:, 1] * d[:, 0]
            better = dist < best_d
            best_d = np.where(better, dist, best_d)
            best_s = np.where(better, prof.s[i] + t, best_s)
            best_sd = np.where(better, np.where(np.abs(sd) > 0, sd, dist), best_sd)
        return best_s, theta, best_sd

    def signed_distance(self, points: FloatArray) -> FloatArray:
        """Signed distance of 3D points from the envelope, m (positive outside)."""
        return self.locate(points)[2]

    def theta_at(self, gore: int, across: float = 0.0) -> float:
        """Azimuth of a point ``across`` (fraction from the centreline) in a gore, rad."""
        return (gore - 0.5 + across) * self.gore_angle

    def gore_position(self, theta: FloatArray) -> FloatArray:
        """Azimuth in gore widths from seam 0, in :math:`[0, N)` (gore k spans [k-1, k))."""
        out: FloatArray = np.mod(np.asarray(theta, float) / self.gore_angle, self.gore_count)
        return out

    def half_width(self, s: FloatArray) -> FloatArray:
        """Flat gore half-width at tape positions ``s`` (m), m."""
        return gore_half_widths(self.profile, self.width_model, np.atleast_1d(s))[1]

    def row_index(self, s: FloatArray) -> IntArray:
        """Index of the row containing each tape position (m)."""
        tops = np.array([r.s_top for r in self.rows[:-1]])
        out: IntArray = np.searchsorted(tops, np.atleast_1d(s), side="right")
        return out


# --------------------------------------------------------------------------------------
# Primitive definitions
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Placement:
    """Where a primitive sits on the envelope and how its axis leans.

    Attributes
    ----------
    gore : int
        Gore number of the base point, from 1.
    tape_position : float
        Tape arc length of the base point from the mouth, m.
    across : float
        Fraction of the gore width from its centreline, in [-0.5, 0.5] (0: centreline,
        +-0.5: the load tapes either side).
    lean_deg : float
        Lean of the axis from the envelope normal, deg, in [0, 75].
    lean_toward_deg : float
        Direction of the lean in the tangent plane, deg: 0 up the tape (towards the
        crown), 90 towards the next gore, 180 towards the mouth.
    """

    gore: int
    tape_position: float
    across: float = 0.0
    lean_deg: float = 0.0
    lean_toward_deg: float = 0.0


@dataclass(frozen=True)
class Dome:
    """A half-spheroid blister, lobe or ear (see module docstring).

    Attributes
    ----------
    name : str
        Feature name (piece labels start with it).
    placement : Placement
        Base point and lean.
    base_radius : float
        Radius :math:`a` of the base circle, m.
    height : float
        Height :math:`h` of the dome above its base circle along the axis, m.
    gores : int
        Number of skin gores M (>= 3).
    marks_per_piece : int
        Match marks per gore on the rim (>= 1).
    cap_radius : float
        Radius :math:`r_c` of a flat cap that closes the top, m (0: the gores meet in a
        point). The meridian stops where :math:`\\rho = r_c`.
    seam_offset : float
        Turn of every seam round the axis, rad (:func:`seam_angles`).
    panel_widths : tuple of float
        Relative widths of the gores round the axis, one per gore (empty: all equal).
    splits : tuple of float
        Horizontal splits, fractions of the meridian's arc length from the base circle
        (:func:`split_heights`; empty: one tier).
    crown_offset : float or None
        Seam turn at the crown, rad: where the seams meet the cap (or the tip) round the
        axis, as ``seam_offset`` at the rim (None: the same as at the rim). The seams
        turn smoothly from their rim angle to their crown angle (:func:`crown_seam_angles`).
    crown_widths : tuple of float
        Relative widths of the pieces at the crown (empty: as at the rim).
    cap_shift : float
        Move the cap off the tip, m: its centre lies this far down the skin from the
        tip, on the meridian ``cap_direction`` (0: centred on the axis). The cap stays a
        flat disc, square to the skin there and as deep as the centred cap; it must still
        cover the tip (needs ``cap_radius`` > 0).
    cap_direction : float
        Angle round the axis towards which the cap moves, rad (as the seam angles).
    crown : CrownShape or None
        Shape of the cap seen from above, round the point where the panels meet
        (:mod:`envelopelab.features.crown`, ADR-0054; None: a circle of ``cap_radius``).
        The cap is the skin inside the outline's prism along the axis, cut off and
        flattened; needs ``cap_radius`` > 0.
    """

    name: str
    placement: Placement
    base_radius: float
    height: float
    gores: int = 8
    marks_per_piece: int = 2
    cap_radius: float = 0.0
    seam_offset: float = 0.0
    panel_widths: tuple[float, ...] = ()
    splits: tuple[float, ...] = ()
    split_lines: tuple[SplitLine, ...] = ()
    crown_offset: float | None = None
    crown_widths: tuple[float, ...] = ()
    cap_shift: float = 0.0
    cap_direction: float = 0.0
    crown: CrownShape | None = None

    kind: PrimitiveKind = field(default="dome", init=False)

    @property
    def pieces(self) -> int:
        """Number of skin pieces round the axis (a cap is extra)."""
        return self.gores

    @property
    def closed_tip(self) -> bool:
        """True when a flat cap closes the top (otherwise the gores meet in a point)."""
        return self.cap_radius > 0.0

    @property
    def tip_radius(self) -> float:
        """Radius of the tip circle, m (0: an apex)."""
        return self.cap_radius

    @property
    def _w_tip(self) -> float:
        return math.acos(min(self.cap_radius / self.base_radius, 1.0))

    @property
    def tip_height(self) -> float:
        """Height of the tip above the base circle along the axis, m."""
        return self.height * math.sin(self._w_tip)

    def meridian(self, count: int = 2001) -> tuple[FloatArray, FloatArray]:
        """Dense skin meridian :math:`(\\rho, \\zeta)` from the base circle to the tip, m."""
        w = np.linspace(0.0, self._w_tip, count)
        return self.base_radius * np.cos(w), self.height * np.sin(w)

    def validate(self) -> None:
        """Raise :class:`PrimitiveError` for out-of-range values."""
        _check_common(self.name, self.placement, self.marks_per_piece)
        if self.base_radius <= 0.0 or self.height <= 0.0:
            raise PrimitiveError(f"{self.name}: dome radius and height must be positive")
        if not 0.0 <= self.cap_radius < self.base_radius:
            raise PrimitiveError(f"{self.name}: cap radius must be between 0 and the base radius")
        if self.gores < 3:
            raise PrimitiveError(f"{self.name}: a dome needs at least 3 gores")
        _check_layout(self)


@dataclass(frozen=True)
class Tube:
    """A straight frustum (horn, nose, mast) closed by a flat tip disc.

    Attributes
    ----------
    name : str
        Feature name.
    placement : Placement
        Base point and lean.
    base_radius, tip_radius : float
        Radii :math:`r_b \\ge r_t \\ge 0` of the base and tip circles, m (``tip_radius``
        0: a pointed horn without a tip disc).
    length : float
        Axial length :math:`L` from the base circle to the tip, m.
    panels : int
        Number of skin panels M (>= 1).
    marks_per_piece : int
        Match marks per panel on the rim (>= 1).
    seam_offset : float
        Turn of every seam round the axis, rad (:func:`seam_angles`).
    panel_widths : tuple of float
        Relative widths of the panels round the axis, one per panel (empty: all equal).
    splits : tuple of float
        Horizontal splits, fractions of the slant length from the base circle
        (:func:`split_heights`; empty: one tier).
    crown_offset : float or None
        Seam turn at the crown, rad: where the seams meet the cap (or the tip) round the
        axis, as ``seam_offset`` at the rim (None: the same as at the rim). The seams
        turn smoothly from their rim angle to their crown angle (:func:`crown_seam_angles`).
    crown_widths : tuple of float
        Relative widths of the pieces at the crown (empty: as at the rim).
    """

    name: str
    placement: Placement
    base_radius: float
    tip_radius: float
    length: float
    panels: int = 4
    marks_per_piece: int = 2
    seam_offset: float = 0.0
    panel_widths: tuple[float, ...] = ()
    splits: tuple[float, ...] = ()
    split_lines: tuple[SplitLine, ...] = ()
    crown_offset: float | None = None
    crown_widths: tuple[float, ...] = ()

    kind: PrimitiveKind = field(default="tube", init=False)

    @property
    def pieces(self) -> int:
        """Number of skin pieces round the axis (the tip disc is extra)."""
        return self.panels

    @property
    def closed_tip(self) -> bool:
        """True when a flat disc closes the tip."""
        return self.tip_radius > 0.0

    @property
    def tip_height(self) -> float:
        """Height of the tip above the base circle along the axis, m."""
        return self.length

    def meridian(self, count: int = 2001) -> tuple[FloatArray, FloatArray]:
        """Skin meridian from the base circle to the tip, m (a straight generator)."""
        f = np.linspace(0.0, 1.0, count)
        return (
            self.base_radius + f * (self.tip_radius - self.base_radius),
            f * self.length,
        )

    def validate(self) -> None:
        """Raise :class:`PrimitiveError` for out-of-range values."""
        _check_common(self.name, self.placement, self.marks_per_piece)
        if self.base_radius <= 0.0 or self.length <= 0.0:
            raise PrimitiveError(f"{self.name}: tube radius and length must be positive")
        if not 0.0 <= self.tip_radius <= self.base_radius:
            raise PrimitiveError(f"{self.name}: tip radius must be between 0 and the base radius")
        if self.panels < 1:
            raise PrimitiveError(f"{self.name}: a tube needs at least one panel")
        _check_layout(self)


@dataclass(frozen=True)
class Revolved:
    r"""Any profile revolved about the axis: nose, bulb, onion, ball, flared horn.

    Attributes
    ----------
    name : str
        Feature name.
    placement : Placement
        Base point and lean.
    profile : tuple of (float, float)
        Meridian points :math:`(\rho, \zeta)` from the base circle (:math:`\zeta = 0`,
        :math:`\rho > 0`) to the tip, m: distance from the axis and height along it. The
        last point on the axis (:math:`\rho = 0`) closes the shape in an apex (or a cap,
        see ``cap_radius``); otherwise a flat disc of the last radius closes it.
    gores : int
        Number of skin gores M (>= 3).
    smooth : bool
        Interpolate the points with a cubic spline (otherwise straight segments).
    marks_per_piece : int
        Match marks per gore on the rim (>= 1).
    cap_radius : float
        For a profile ending on the axis: radius :math:`r_c` of a flat cap that closes the
        top instead of an apex, m (0: an apex). The meridian stops where it last comes in
        to :math:`\rho = r_c`.
    seam_offset : float
        Turn of every seam round the axis, rad (:func:`seam_angles`).
    panel_widths : tuple of float
        Relative widths of the gores round the axis, one per gore (empty: all equal).
    splits : tuple of float
        Horizontal splits, fractions of the meridian's arc length from the base circle
        (:func:`split_heights`; empty: one tier).
    crown_offset : float or None
        Seam turn at the crown, rad: where the seams meet the cap (or the tip) round the
        axis, as ``seam_offset`` at the rim (None: the same as at the rim). The seams
        turn smoothly from their rim angle to their crown angle (:func:`crown_seam_angles`).
    crown_widths : tuple of float
        Relative widths of the pieces at the crown (empty: as at the rim).
    cap_shift : float
        Move the cap off the tip, m: its centre lies this far down the skin from the
        tip, on the meridian ``cap_direction`` (0: centred on the axis). The cap stays a
        flat disc, square to the skin there and as deep as the centred cap; it must still
        cover the tip (needs ``cap_radius`` > 0).
    cap_direction : float
        Angle round the axis towards which the cap moves, rad (as the seam angles).
    crown : CrownShape or None
        Shape of the cap seen from above, round the point where the panels meet
        (:mod:`envelopelab.features.crown`, ADR-0054; None: a circle of ``cap_radius``).
        The cap is the skin inside the outline's prism along the axis, cut off and
        flattened; needs ``cap_radius`` > 0.
    curve : BezierPath or None
        The meridian as anchors and tangent handles (:mod:`envelopelab.curves`, ADR-0077;
        None: ``profile`` interpolated as ``smooth`` says). When set, ``profile`` is its
        anchor points and ``smooth`` is ignored.
    """

    name: str
    placement: Placement
    profile: tuple[tuple[float, float], ...]
    gores: int = 12
    smooth: bool = True
    marks_per_piece: int = 2
    cap_radius: float = 0.0
    seam_offset: float = 0.0
    panel_widths: tuple[float, ...] = ()
    splits: tuple[float, ...] = ()
    split_lines: tuple[SplitLine, ...] = ()
    crown_offset: float | None = None
    crown_widths: tuple[float, ...] = ()
    cap_shift: float = 0.0
    cap_direction: float = 0.0
    crown: CrownShape | None = None
    curve: BezierPath | None = None

    kind: PrimitiveKind = field(default="revolved", init=False)

    @property
    def pieces(self) -> int:
        """Number of skin pieces round the axis (a tip disc is extra)."""
        return self.gores

    @property
    def _capped(self) -> bool:
        return float(self.profile[-1][0]) <= 0.0 and self.cap_radius > 0.0

    @property
    def tip_radius(self) -> float:
        """Radius of the tip circle, m (0: an apex)."""
        return self.cap_radius if self._capped else float(self.profile[-1][0])

    @property
    def closed_tip(self) -> bool:
        """True when a flat disc closes the tip."""
        return self.tip_radius > 0.0

    @property
    def tip_height(self) -> float:
        """Height of the tip above the base circle along the axis, m."""
        if self._capped:
            return float(self.meridian(4001)[1][-1])
        return float(self.profile[-1][1])

    def meridian(self, count: int = 2001) -> tuple[FloatArray, FloatArray]:
        """Dense skin meridian from the base circle to the tip (or the cap), m."""
        if not self._capped:
            return self._full_meridian(count)
        rho, zeta = self._full_meridian(max(count, 4001))
        rc = self.cap_radius
        # Cut where the meridian last comes in to the cap radius, then resample evenly.
        i = int(np.flatnonzero(rho >= rc)[-1])
        f = (rho[i] - rc) / (rho[i] - rho[i + 1])
        r = np.append(rho[: i + 1], rc)
        z = np.append(zeta[: i + 1], zeta[i] + f * (zeta[i + 1] - zeta[i]))
        arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(r), np.diff(z)))])
        t = np.linspace(0.0, arc[-1], count)
        return np.interp(t, arc, r), np.interp(t, arc, z)

    def _full_meridian(self, count: int) -> tuple[FloatArray, FloatArray]:
        if self.curve is not None:
            # The anchor curve, sampled densely and spaced evenly along its arc length.
            dense = self.curve.sample(256)
            arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
            t = np.linspace(0.0, arc[-1], count)
            rho_c = np.interp(t, arc, dense[:, 0])
            return np.clip(rho_c, 0.0, None), np.interp(t, arc, dense[:, 1])
        pts = np.asarray(self.profile, dtype=np.float64)
        chord = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        t = np.linspace(0.0, chord[-1], count)
        if self.smooth and len(pts) > 2:
            from scipy.interpolate import CubicSpline

            rho = CubicSpline(chord, pts[:, 0])(t)
            zeta = CubicSpline(chord, pts[:, 1])(t)
            return np.clip(rho, 0.0, None), zeta
        return np.interp(t, chord, pts[:, 0]), np.interp(t, chord, pts[:, 1])

    def validate(self) -> None:
        """Raise :class:`PrimitiveError` for out-of-range values."""
        _check_common(self.name, self.placement, self.marks_per_piece)
        pts = np.asarray(self.profile, dtype=np.float64)
        if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 2:
            raise PrimitiveError(f"{self.name}: a profile needs at least two (rho, zeta) points")
        if pts[0, 1] != 0.0 or pts[0, 0] <= 0.0:
            raise PrimitiveError(f"{self.name}: the profile must start at zeta = 0 with rho > 0")
        if np.any(pts[:-1, 0] <= 0.0) or pts[-1, 0] < 0.0:
            raise PrimitiveError(f"{self.name}: only the last profile point may lie on the axis")
        if np.any(np.linalg.norm(np.diff(pts, axis=0), axis=1) <= 0.0):
            raise PrimitiveError(f"{self.name}: profile points must be distinct")
        if self.gores < 3:
            raise PrimitiveError(f"{self.name}: a revolved shape needs at least 3 gores")
        rho, _ = self._full_meridian(2001)
        if np.any(rho[:-1] <= 0.0):
            raise PrimitiveError(f"{self.name}: the smoothed profile crosses the axis")
        if self.cap_radius < 0.0:
            raise PrimitiveError(f"{self.name}: cap radius must not be negative")
        if self.cap_radius > 0.0 and pts[-1, 0] > 0.0:
            raise PrimitiveError(f"{self.name}: a cap closes only a profile that ends on the axis")
        if self.cap_radius >= float(rho.max()):
            raise PrimitiveError(f"{self.name}: cap radius must be less than the widest radius")
        _check_layout(self)


@dataclass(frozen=True)
class FreeformShape:
    """Any shape modelled as a triangle mesh (e.g. in Blender); see
    :mod:`envelopelab.features.freeform`.

    Attributes
    ----------
    name : str
        Feature name.
    placement : Placement
        Base point and lean of the mesh's frame.
    mesh : ReferenceMesh
        Closed triangle mesh in its own frame, m: :math:`z` along the axis out of the
        envelope, :math:`x` up the tape, origin at the base point; sunk a little below
        :math:`z = 0` so it reaches into the envelope
        (:func:`envelopelab.io.blender.read_shape_mesh`).
    panels : int
        Number of skin panels M (>= 2), cut along half-planes through the axis.
    marks_per_piece : int
        Match marks per panel on the rim (>= 1).
    cap_radius : float
        Radius :math:`r_c` of the cap round the pole, m (0: the panels meet in a point at
        the pole). The part of the mesh round the pole inside the cylinder
        :math:`\\rho = r_c` about the axis is cut off as one more piece, the cap, and the
        panels end on its edge.
    seam_offset : float
        Turn of every seam round the axis, rad (:func:`seam_angles`).
    panel_widths : tuple of float
        Relative widths of the panels round the axis, one per panel (empty: all equal).
    seam_centre : (float, float)
        Where the panels meet, seen from above: the seam line's offset from the axis in
        the shape's frame, m (:math:`x` up the tape, :math:`y` across the gores; 0, 0:
        on the axis). The seams are cut along half-planes about the line through it
        parallel to the axis, and meet where that line leaves the mesh (ADR-0052).
    crown : CrownShape or None
        Shape of the cap seen from above round where the panels meet (ADR-0054; None: a
        circle of ``cap_radius``); needs ``cap_radius`` > 0.
    splits : tuple of float
        Horizontal splits (ADR-0069): every panel is cut across by planes square to the
        axis at these fractions of the height of the top (where the axis leaves the mesh)
        above the base point, increasing in (0, 1), giving tiers ``A`` (at the rim),
        ``B``, ...; each must lie above the footprint and below the cap.
    """

    name: str
    placement: Placement
    mesh: ReferenceMesh = field(repr=False)
    panels: int = 6
    marks_per_piece: int = 2
    cap_radius: float = 0.0
    seam_offset: float = 0.0
    panel_widths: tuple[float, ...] = ()
    seam_centre: tuple[float, float] = (0.0, 0.0)
    crown: CrownShape | None = None
    splits: tuple[float, ...] = ()
    split_lines: tuple[SplitLine, ...] = ()

    kind: PrimitiveKind = field(default="mesh", init=False)

    @property
    def pieces(self) -> int:
        """Number of skin panels (a cap is extra)."""
        return self.panels

    @property
    def closed_tip(self) -> bool:
        """True with a cap; otherwise the panels meet at the pole."""
        return self.cap_radius > 0.0

    @property
    def tip_radius(self) -> float:
        """Radius of the cap circle, m (0: the panels meet in a point)."""
        return self.cap_radius

    @property
    def tip_height(self) -> float:
        """Highest point of the mesh along the axis, m."""
        return float(np.asarray(self.mesh.vertices)[:, 2].max())

    def validate(self) -> None:
        """Raise :class:`PrimitiveError` for out-of-range values."""
        _check_common(self.name, self.placement, self.marks_per_piece)
        if len(self.mesh.triangles) < 4:
            raise PrimitiveError(f"{self.name}: the mesh has too few triangles")
        if self.panels < 2:
            raise PrimitiveError(f"{self.name}: a free-form shape needs at least 2 panels")
        if self.cap_radius < 0.0:
            raise PrimitiveError(f"{self.name}: cap radius must not be negative")
        if not all(math.isfinite(float(c)) for c in self.seam_centre):
            raise PrimitiveError(f"{self.name}: the meeting point must be a number")
        f = list(self.splits)
        if any(not 0.0 < v < 1.0 for v in f) or any(b <= a for a, b in zip(f, f[1:], strict=False)):
            raise PrimitiveError(f"{self.name}: splits must increase within (0, 1)")
        _check_layout(self)

    @property
    def widest_radius(self) -> float:
        """Widest distance of the mesh from its axis seen from above, m (the radius the
        meeting point's fractions are given in, ADR-0052)."""
        v = np.asarray(self.mesh.vertices, dtype=np.float64)
        return float(np.hypot(v[:, 0], v[:, 1]).max())


Primitive = Dome | Tube | Revolved | FreeformShape
RevolvedPrimitive = Dome | Tube | Revolved


#: Narrowest piece :func:`seam_angles` allows, as a fraction of a turn (source: assumed;
#: a piece narrower than a degree cannot be sewn).
MIN_PANEL_FRACTION = 1.0 / 360.0
#: Least distance between two horizontal splits, and from a split to the base circle or
#: the tip, as a fraction of the meridian (source: assumed).
MIN_SPLIT_GAP = 0.02
#: Tier letters of split pieces, from the rim up (at most this many tiers).
TIER_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _check_layout(primitive: Primitive) -> None:
    """Raise :class:`PrimitiveError` for a panel layout that cannot be cut."""
    name, m = primitive.name, primitive.pieces
    if getattr(primitive, "crown", None) is not None and not primitive.closed_tip:
        raise PrimitiveError(f"{name}: a shaped crown needs a cap (set a cap diameter)")
    widths = primitive.panel_widths
    if widths:
        if len(widths) != m:
            raise PrimitiveError(
                f"{name}: {len(widths)} panel widths given for {m} pieces round the axis"
            )
        w = np.asarray(widths, dtype=np.float64)
        if not np.all(np.isfinite(w)) or np.any(w <= 0.0):
            raise PrimitiveError(f"{name}: panel widths must be positive")
        if float(w.min() / w.sum()) < MIN_PANEL_FRACTION:
            raise PrimitiveError(f"{name}: a panel is narrower than one degree round the axis")
    if not math.isfinite(primitive.seam_offset):
        raise PrimitiveError(f"{name}: the seam turn must be a number")
    crown = getattr(primitive, "crown_widths", ())
    if crown:
        if len(crown) != m:
            raise PrimitiveError(
                f"{name}: {len(crown)} crown widths given for {m} pieces round the axis"
            )
        c = np.asarray(crown, dtype=np.float64)
        if not np.all(np.isfinite(c)) or np.any(c <= 0.0):
            raise PrimitiveError(f"{name}: crown widths must be positive")
        if float(c.min() / c.sum()) < MIN_PANEL_FRACTION:
            raise PrimitiveError(f"{name}: a panel is narrower than one degree at the crown")
    offset = getattr(primitive, "crown_offset", None)
    if offset is not None and not math.isfinite(offset):
        raise PrimitiveError(f"{name}: the crown seam turn must be a number")
    shift = float(getattr(primitive, "cap_shift", 0.0))
    if not math.isfinite(shift) or shift < 0.0:
        raise PrimitiveError(f"{name}: the cap shift must be a distance of 0 or more")
    if shift > 0.0 and not primitive.closed_tip:
        raise PrimitiveError(f"{name}: only a cap can be moved off the tip (set a cap first)")
    if not math.isfinite(float(getattr(primitive, "cap_direction", 0.0))):
        raise PrimitiveError(f"{name}: the cap direction must be a number")
    if primitive.splits:
        if len(primitive.splits) >= len(TIER_LETTERS):
            raise PrimitiveError(f"{name}: at most {len(TIER_LETTERS) - 1} horizontal splits")
        lines = getattr(primitive, "split_lines", ())
        if lines and len(lines) != len(primitive.splits):
            raise PrimitiveError(f"{name}: one split line per horizontal split")
        for k, line in enumerate(lines):
            if line.kind == "custom":
                v = np.asarray(line.seams, dtype=np.float64)
                if len(v) != m:
                    raise PrimitiveError(
                        f"{name}: split {k + 1} needs a height at each of the {m} seams"
                    )
                if (
                    not np.all(np.isfinite(v))
                    or np.any(v <= MIN_SPLIT_GAP)
                    or np.any(v >= 1.0 - MIN_SPLIT_GAP)
                ):
                    raise PrimitiveError(
                        f"{name}: split {k + 1}'s seam heights must lie within "
                        f"{MIN_SPLIT_GAP:.0%} and {1 - MIN_SPLIT_GAP:.0%}"
                    )
        edges = np.concatenate([[0.0], np.asarray(primitive.splits, dtype=np.float64), [1.0]])
        if not np.all(np.isfinite(edges)) or np.any(np.diff(edges) < MIN_SPLIT_GAP):
            raise PrimitiveError(
                f"{name}: horizontal splits must increase within (0, 1) and lie at least "
                f"{MIN_SPLIT_GAP:.0%} of the profile apart and from its ends"
            )


def seam_angles(primitive: Primitive | _CrownLayout) -> FloatArray:
    r"""Angles of the seams round the axis, rad: ``pieces + 1`` values, the last one a
    turn after the first.

    Piece :math:`k` spans :math:`[\phi_k, \phi_{k+1}]`, of width
    :math:`\Delta_k = 2\pi w_k / \sum w` for the relative widths :math:`w`
    (``panel_widths``; equal when empty), and piece 1 is centred on the seam turn
    :math:`\phi_{off}` (``seam_offset``): :math:`\phi_0 = \phi_{off} - \Delta_0 / 2`.
    With equal widths, :math:`\phi_j = \phi_{off} + 2\pi j / M - \pi / M`.
    """
    m = primitive.pieces
    offset = float(primitive.seam_offset)
    if not primitive.panel_widths:
        out: FloatArray = offset + 2.0 * math.pi * np.arange(m + 1) / m - math.pi / m
        return out
    w = np.asarray(primitive.panel_widths, dtype=np.float64)
    turn = 2.0 * math.pi * np.concatenate([[0.0], np.cumsum(w)]) / w.sum()
    turn[-1] = 2.0 * math.pi
    out = offset - 0.5 * turn[1] + turn
    return cast(FloatArray, out)


def crown_seam_angles(primitive: Primitive) -> FloatArray:
    r"""Angles where the seams meet the crown (the cap or the tip), rad: ``pieces + 1``
    values, as :func:`seam_angles` for the crown's turn and widths (``crown_offset``,
    ``crown_widths``; each as at the rim when unset), and on the branch nearest the rim's
    angles: :math:`\phi^c_0 - \phi_0 \in (-\pi, \pi]`.
    """
    offset = getattr(primitive, "crown_offset", None)
    widths = getattr(primitive, "crown_widths", ())
    rim = seam_angles(primitive)
    if offset is None and not widths:
        return rim
    crown = seam_angles(
        _CrownLayout(
            primitive.pieces,
            primitive.seam_offset if offset is None else float(offset),
            tuple(widths) or tuple(primitive.panel_widths),
        )
    )
    shift = float(rim[0] - crown[0])
    crown = crown + 2.0 * math.pi * round(shift / (2.0 * math.pi))
    return crown


@dataclass(frozen=True)
class _CrownLayout:
    """The crown's pieces, turn and widths, for :func:`seam_angles`."""

    pieces: int
    seam_offset: float
    panel_widths: tuple[float, ...]


def twisted(primitive: Primitive) -> bool:
    """True when the seams meet the crown at other angles than they leave the rim."""
    if isinstance(primitive, FreeformShape):
        return False
    return bool(np.any(np.abs(crown_seam_angles(primitive) - seam_angles(primitive)) > 1e-12))


def shaped_crown(primitive: Primitive) -> bool:
    """True when the cap has a crown outline other than a circle (ADR-0054)."""
    return getattr(primitive, "crown", None) is not None and primitive.closed_tip


def cap_moved(primitive: Primitive) -> bool:
    """True when the cap is moved off the tip (``cap_shift`` > 0)."""
    return float(getattr(primitive, "cap_shift", 0.0)) > 0.0


def _from_tip(rho: FloatArray, zeta: FloatArray) -> tuple[FloatArray, FloatArray, float]:
    """Arc length from the tip and radius on a pointed meridian, from the tip down to its
    widest point (radius made non-decreasing), and that widest radius, m."""
    rho = np.asarray(rho, float)[::-1]
    zeta = np.asarray(zeta, float)[::-1]
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(rho), np.diff(zeta)))])
    k = int(np.argmax(rho))
    widest = float(rho[k])
    return s[: k + 1], np.maximum.accumulate(rho[: k + 1]), widest


def meeting_point_shift(
    rho: FloatArray, zeta: FloatArray, across: float, up: float
) -> tuple[float, float]:
    r"""Cap move (distance down the skin from the tip, m, and direction, rad) that puts
    the point where the panels meet at plan fractions ``across``, ``up``.

    Seen from above the shape (along its axis), the meeting point sits at
    :math:`(x, y) = R\,(a, u)` from the tip, :math:`R` the shape's widest radius,
    :math:`a` across in the shape's frame (along :math:`\mathbf{b}_2`, towards the
    previous gore) and :math:`u` up the tape. The skin point
    with that plan position lies on the meridian in direction
    :math:`\psi = \operatorname{atan2}(a, u)` (0 up the tape, as ``cap_direction``) at
    radius :math:`\rho = R\sqrt{a^2 + u^2}`, which the meridian first reaches at arc
    length :math:`s` from the tip: the cap's ``cap_shift`` = :math:`s`.

    Parameters
    ----------
    rho, zeta : ndarray
        The pointed meridian (no cap) from the base circle to the tip, m.
    across, up : float
        Plan fractions of the widest radius, -1 to 1 each, :math:`a^2 + u^2 \le 1`.

    Returns
    -------
    (float, float)
        Distance down the skin from the tip, m, and direction round the axis, rad.

    Raises
    ------
    PrimitiveError
        When the point lies outside the shape's outline seen from above.

    Notes
    -----
    Valid for meridians whose radius grows from the tip down to the widest point (domes,
    most revolved shapes); a radius that shrinks again on the way down is taken as its
    running maximum, so the first point reaching each radius is used.
    """
    h = math.hypot(float(across), float(up))
    if not math.isfinite(h) or h > 1.0 + 1e-9:
        raise PrimitiveError(
            "the meeting point must lie inside the shape seen from above (across² + up² at most 1)"
        )
    if h == 0.0:
        return 0.0, 0.0
    s, r, widest = _from_tip(rho, zeta)
    shift = float(np.interp(min(h, 1.0) * widest, r, s))
    return shift, math.atan2(float(across), float(up))


def meeting_point_plan(
    rho: FloatArray, zeta: FloatArray, shift: float, direction: float
) -> tuple[float, float]:
    """Plan fractions (across, up) of a cap moved ``shift`` m down the skin towards
    ``direction`` (rad): the inverse of :func:`meeting_point_shift`.

    Parameters
    ----------
    rho, zeta : ndarray
        The pointed meridian (no cap) from the base circle to the tip, m.
    shift : float
        Distance down the skin from the tip, m.
    direction : float
        Direction round the axis, rad (0 up the tape).

    Returns
    -------
    (float, float)
        Across and up, fractions of the widest radius.
    """
    if shift <= 0.0:
        return 0.0, 0.0
    s, r, widest = _from_tip(rho, zeta)
    h = float(np.interp(shift, s, r)) / widest
    return h * math.sin(direction), h * math.cos(direction)


SplitKind = Literal["circle", "footprint", "custom"]


@dataclass(frozen=True)
class SplitLine:
    """The line a horizontal split follows round the skin (ADR-0070).

    Attributes
    ----------
    kind : {"circle", "footprint", "custom"}
        ``circle``: at its fraction of the profile's length from the base circle (a mesh
        shape: a plane square to its axis), as before; ``footprint``: at its fraction of
        every seam's length from the rim up (a mesh shape: of the height above the rim),
        so it runs parallel to the rim and becomes a circle towards the top; ``custom``:
        at its own fraction at every seam, smoothly between them.
    seams : tuple of float
        For ``custom``: the fraction at every seam, seam 1 first, each in (0, 1).
    """

    kind: SplitKind = "circle"
    seams: tuple[float, ...] = ()


def split_line(primitive: Primitive, i: int) -> SplitLine:
    """The line of split ``i`` (a circle unless set)."""
    lines = getattr(primitive, "split_lines", ())
    return lines[i] if i < len(lines) else SplitLine()


def split_shares(primitive: Primitive, i: int, phi: FloatArray) -> FloatArray:
    """Fraction of the seam length above the rim at which split ``i`` (not a circle)
    crosses the skin's meridians ``phi`` (rad): the split's own fraction for
    ``footprint``; for ``custom`` its seam values, joined by a periodic cubic spline in
    the angle round the axis (a constant for a single seam)."""
    phi = np.asarray(phi, dtype=np.float64)
    line = split_line(primitive, i)
    if line.kind != "custom" or not line.seams:
        return np.full(np.shape(phi), float(primitive.splits[i]))
    vals = np.asarray(line.seams, dtype=np.float64)
    if len(vals) == 1:
        return np.full(np.shape(phi), float(vals[0]))
    from scipy.interpolate import CubicSpline

    seams = np.asarray(_seams(primitive)[:-1], dtype=np.float64)
    x = np.concatenate([seams, [seams[0] + 2.0 * math.pi]])
    spline = CubicSpline(x, np.concatenate([vals, vals[:1]]), bc_type="periodic")
    out: FloatArray = spline(seams[0] + np.mod(phi - seams[0], 2.0 * math.pi))
    return out


def split_heights(primitive: Primitive, total: float) -> FloatArray:
    """Meridian arc lengths of the horizontal splits from the base circle, m.

    ``total`` is the meridian's arc length from the base circle to the tip (or the cap's
    edge), m; split :math:`i` is at :math:`f_i` ``total`` for the fractions ``splits``.
    """
    out: FloatArray = np.asarray(primitive.splits, dtype=np.float64) * float(total)
    return out


def _check_common(name: str, placement: Placement, marks: int) -> None:
    if not -0.5 <= placement.across <= 0.5:
        raise PrimitiveError(f"{name}: 'across' must be within [-0.5, 0.5]")
    if not 0.0 <= placement.lean_deg <= 75.0:
        raise PrimitiveError(f"{name}: lean must be within [0, 75] deg")
    if marks < 1:
        raise PrimitiveError(f"{name}: at least one match mark per piece")


# --------------------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AttachmentLine:
    """The footprint's run across one host panel, in that panel's pattern coordinates.

    Attributes
    ----------
    gore : int
        Host gore number, from 1.
    row : str
        Host row label.
    points : ndarray, shape (n, 2)
        Finished-pattern coordinates, m: ``x`` across from the gore centreline, ``y`` up
        from the row's finished bottom seam line.
    """

    gore: int
    row: str
    points: FloatArray = field(repr=False)

    @property
    def length(self) -> float:
        """Length of the run on the flat panel, m."""
        return float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum())


@dataclass(frozen=True)
class MatchMark:
    """A numbered mark on the footprint and the matching mark on the skin rim.

    Attributes
    ----------
    number : int
        Mark number, from 1 at the top of the feature (:math:`\\phi = 0`).
    phi_deg : float
        Angle round the axis of the mark on the skin rim, deg.
    gore, row : int, str
        Host panel carrying the mark.
    host_xy : tuple of float
        Mark in the host panel's pattern coordinates, m.
    piece : str
        Skin piece carrying the mark on its rim.
    piece_xy : tuple of float
        Mark in the skin piece's pattern coordinates, m.
    host_phi_deg : float or None
        Angle round the axis of the mark on the envelope panel, deg (None: ``phi_deg``).
        The envelope marks divide the marked line in the proportions in which the rim
        marks divide the rim, so the ease is spread evenly (:func:`_even_marks`).
    """

    number: int
    phi_deg: float
    gore: int
    row: str
    host_xy: tuple[float, float]
    piece: str
    piece_xy: tuple[float, float]
    host_phi_deg: float | None = None


@dataclass(frozen=True)
class FeedHoleMark:
    """A hole cut in the envelope under the feature.

    Attributes
    ----------
    gore : int
        Gore of the host panel, from 1.
    row : str
        Row of the host panel.
    centre_xy : (float, float)
        Centre in the host panel's pattern coordinates, m.
    radius : float
        Finished radius, m.
    chart_xy : (float, float)
        Centre in the host chart round the base point (hoop arc, tape arc), m; (0, 0) for
        the hole centred under the base point.
    """

    gore: int
    row: str
    centre_xy: tuple[float, float]
    radius: float
    chart_xy: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class CutPiece:
    """One piece of the skin's cutting pattern.

    Attributes
    ----------
    label : str
        Piece label (``<name>-G1`` dome gores, ``<name>-P1`` tube panels,
        ``<name>-TIP`` tip disc or cap).
    finished : ndarray, shape (n, 2)
        Finished (sewn-line) outline, m, counter-clockwise, ``y`` up the piece.
    cut : ndarray, shape (m, 2)
        Cut outline including the seam allowance, m.
    rim : ndarray, shape (k, 2) or None
        Edge sewn to the envelope along the footprint, m (None: a piece of an upper tier,
        a tip disc or a cap).
    edges : dict of str to ndarray
        Other finished edges (``left``, ``right``, ``top``, and ``bottom`` of a piece of
        an upper tier, sewn to the top of the piece below it), m.
    surface_area : float
        Area of the piece on the designed 3D shape, m^2.
    cut_count : int
        Pieces to cut.
    seam_points : tuple of (float, float)
        Of a tip disc or cap: where every skin seam meets its edge, m, seam 1 first (seam
        ``j`` joins pieces ``j - 1`` and ``j``, seam 1 the last piece and the first).
    role : {"panel", "tip"}
        A gore or panel round the axis, or the tip disc or cap that closes the top.
    tier : int
        Tier of a panel from the rim up, from 0 (the tier sewn to the envelope; more than
        one only with horizontal splits).
    index : int
        Position of a panel round the axis, from 0 (piece ``index`` of every tier lies
        between the same two seams).
    """

    label: str
    finished: FloatArray = field(repr=False)
    cut: FloatArray = field(repr=False)
    rim: FloatArray | None = field(repr=False)
    edges: dict[str, FloatArray] = field(repr=False)
    surface_area: float
    cut_count: int = 1
    seam_points: tuple[tuple[float, float], ...] = ()
    role: Literal["panel", "tip"] = "panel"
    tier: int = 0
    index: int = 0

    @property
    def flat_area(self) -> float:
        """Finished flat area, m^2."""
        return polygon_area(self.finished)

    @property
    def size(self) -> tuple[float, float]:
        """Finished width and height of the piece, m."""
        span = self.finished.max(axis=0) - self.finished.min(axis=0)
        return float(span[0]), float(span[1])


@dataclass(frozen=True)
class DesignCheck:
    """A check on the derived pattern.

    Attributes
    ----------
    name : str
        Check name.
    value : float
        Measured value (``unit``).
    limit : float
        Limit the value is compared with (``unit``).
    unit : str
        Unit of value and limit.
    severity : {"info", "warning", "error"}
        ``info`` passed or informative; ``warning`` and ``error`` need attention.
    message : str
        What was measured and what to do.
    """

    name: str
    value: float
    limit: float
    unit: str
    severity: CheckSeverity
    message: str

    @property
    def passed(self) -> bool:
        """True for informative checks and passed limits."""
        return self.severity == "info"


@dataclass(frozen=True)
class DesignInputs:
    """The arguments of :func:`design_primitive` besides the primitive and its surface.

    Attributes
    ----------
    seam_allowance : float
        Seam allowance round every skin piece, m.
    feed_hole_radius : float or None
        Radius of the feed hole under the feature, m.
    tolerance : float
        Length tolerance of the pattern checks, m.
    samples : int
        Footprint samples round the axis.
    feed_holes : tuple of (float, float, float)
        Extra feed holes: tape position (m), azimuth (rad) and radius (m).
    seam_clearance : float
        Least distance from a feed hole's edge to its panel's seams, m.
    footprint_slant : float
        Rise of a footprint across a gore above which the gore is cut along it, m.
    """

    seam_allowance: float
    feed_hole_radius: float | None
    tolerance: float
    samples: int
    feed_holes: tuple[tuple[float, float, float], ...]
    seam_clearance: float
    footprint_slant: float


@dataclass
class PrimitiveDesign:
    """Everything derived from one primitive on its envelope (SI units).

    Attributes
    ----------
    primitive : Dome, Tube or Revolved
        Input.
    surface : EnvelopeSurface
        Host envelope.
    base_s, base_theta : float
        Tape position (m) and azimuth (rad) of the base point.
    base_point, axis, b1, b2 : ndarray, shape (3,)
        Base point (m) and the unit axis frame.
    footprint_phi : ndarray
        Angles of the footprint samples round the axis, rad, increasing from 0.
    footprint_points : ndarray, shape (n, 3)
        Footprint on the envelope, m.
    footprint_s, footprint_theta : ndarray
        Tape position (m) and azimuth (rad) of each footprint sample.
    pieces : list of CutPiece
        Skin cutting pattern.
    attachment : list of AttachmentLine
        Footprint runs on the host panels.
    marks : list of MatchMark
        Numbered match marks.
    feed_hole : FeedHoleMark or None
        Hole cut in the envelope under the feature, centred on the base point.
    checks : list of DesignCheck
        Pattern checks.
    mark_ease : ndarray
        Skin rim length minus marked attachment-line length (on the flat envelope
        panels) between match mark ``j`` and the next one, m (see :func:`_even_marks`).
    extra_feed_holes : tuple of FeedHoleMark
        More holes cut in the envelope under the feature, anywhere inside the footprint.
    """

    primitive: Primitive
    surface: EnvelopeSurface
    base_s: float
    base_theta: float
    base_point: FloatArray
    axis: FloatArray
    b1: FloatArray
    b2: FloatArray
    footprint_phi: FloatArray
    footprint_points: FloatArray
    footprint_s: FloatArray
    footprint_theta: FloatArray
    pieces: list[CutPiece]
    attachment: list[AttachmentLine]
    marks: list[MatchMark]
    feed_hole: FeedHoleMark | None
    checks: list[DesignCheck]
    _skin: Any = field(repr=False)
    mark_ease: FloatArray = field(default_factory=lambda: np.zeros(0), repr=False)
    extra_feed_holes: tuple[FeedHoleMark, ...] = ()
    #: A drawing preview (:func:`preview_primitive`): no pieces, attachment, marks or
    #: checks; never a design result.
    preview: bool = False
    #: The arguments :func:`design_primitive` was given besides the primitive and its
    #: surface (lengths m), so the shape can be designed again on another envelope (a
    #: scale model, :mod:`envelopelab.export.scale_model`); None for a preview.
    inputs: DesignInputs | None = None

    @property
    def feed_holes(self) -> tuple[FeedHoleMark, ...]:
        """Every feed hole: the centred one (if any) first, then the extra ones."""
        centred = () if self.feed_hole is None else (self.feed_hole,)
        return centred + self.extra_feed_holes

    @property
    def footprint_length(self) -> float:
        """Length of the footprint line on the envelope, m."""
        p = self.footprint_points
        return float(np.linalg.norm(np.roll(p, -1, axis=0) - p, axis=1).sum())

    @property
    def designed_height(self) -> float:
        """Largest height of the designed skin above the envelope, m."""
        return float(self._skin.max_height())

    @property
    def ok(self) -> bool:
        """True when no check is a warning or an error."""
        return all(c.passed for c in self.checks)

    def as_dict(self) -> dict[str, Any]:
        """JSON-ready summary with units in the keys."""
        p = self.primitive
        return {
            "name": p.name,
            "kind": p.kind,
            "base": {
                "gore": p.placement.gore,
                "across": p.placement.across,
                "tape_position_m": self.base_s,
                "lean_deg": p.placement.lean_deg,
                "lean_toward_deg": p.placement.lean_toward_deg,
            },
            "footprint_length_m": self.footprint_length,
            "designed_height_m": self.designed_height,
            "pieces": [
                {
                    "label": c.label,
                    "cut_count": c.cut_count,
                    "finished_width_m": c.size[0],
                    "finished_height_m": c.size[1],
                    "flat_area_m2": c.flat_area,
                    "surface_area_m2": c.surface_area,
                    "finished_outline_m": c.finished.tolist(),
                    "cut_outline_m": c.cut.tolist(),
                }
                for c in self.pieces
            ],
            "attachment": [
                {"gore": a.gore, "row": a.row, "points_m": a.points.tolist()}
                for a in self.attachment
            ],
            "match_marks": [
                {
                    "number": m.number,
                    "phi_deg": m.phi_deg,
                    "host_phi_deg": m.phi_deg if m.host_phi_deg is None else m.host_phi_deg,
                    "gore": m.gore,
                    "row": m.row,
                    "host_xy_m": list(m.host_xy),
                    "piece": m.piece,
                    "piece_xy_m": list(m.piece_xy),
                }
                for m in self.marks
            ],
            "feed_hole": None
            if self.feed_hole is None
            else {
                "gore": self.feed_hole.gore,
                "row": self.feed_hole.row,
                "centre_xy_m": list(self.feed_hole.centre_xy),
                "radius_m": self.feed_hole.radius,
            },
            "extra_feed_holes": [
                {
                    "gore": h.gore,
                    "row": h.row,
                    "centre_xy_m": list(h.centre_xy),
                    "radius_m": h.radius,
                }
                for h in self.extra_feed_holes
            ],
            "mark_ease_m": self.mark_ease.tolist(),
            "checks": [
                {
                    "name": c.name,
                    "value": c.value,
                    "limit": c.limit,
                    "unit": c.unit,
                    "severity": c.severity,
                    "message": c.message,
                }
                for c in self.checks
            ],
        }


# --------------------------------------------------------------------------------------
# Skin geometry
# --------------------------------------------------------------------------------------


#: Points round a shaped cap's edge and rings from its edge to the tip (source: assumed).
CROWN_RING = 96
CROWN_RINGS = 12


@dataclass
class _ShapedCap:
    """A shaped crown cut from the skin (:meth:`_Skin._crown_section`).

    Attributes
    ----------
    outline : CrownOutline
        The cap's outline round the meeting point, plan m.
    centre : ndarray, shape (2,)
        Plan position of the meeting point from the axis (across, up), m.
    top : ndarray
        Path position of the cap's edge on the skin's meridians ``phi``, m.
    point : ndarray, shape (3,)
        The meeting point on the skin, m.
    """

    outline: CrownOutline
    centre: FloatArray
    top: FloatArray
    point: FloatArray


class _Skin:
    """Skin surface :math:`\\mathbf{S}(t, \\phi)` from the footprint (t=0) to the tip (t=1)."""

    def __init__(
        self,
        primitive: RevolvedPrimitive,
        surface: EnvelopeSurface,
        base: FloatArray,
        axis: FloatArray,
        b1: FloatArray,
        b2: FloatArray,
        samples: int,
    ) -> None:
        self.primitive = primitive
        self.surface = surface
        self.base, self.axis, self.b1, self.b2 = base, axis, b1, b2
        shaped = shaped_crown(primitive)
        moved = cap_moved(primitive) or shaped
        # A moved or shaped cap trims the whole (pointed) skin with its plane: the meridian runs on
        # to the tip; ``total`` stays the centred cap's ring (the splits' 100 %).
        source = (
            dataclasses.replace(primitive, cap_radius=0.0)  # type: ignore[arg-type]
            if moved
            else primitive
        )
        rho, zeta = source.meridian()
        sigma = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(rho), np.diff(zeta)))])
        self.rho_m, self.zeta_m, self.sigma = rho, zeta, sigma
        self.total = float(sigma[-1])
        self.total_full = self.total
        if moved:
            r_c, z_c = primitive.meridian()
            self.total = float(np.sum(np.hypot(np.diff(r_c), np.diff(z_c))))
        tangent = np.array([rho[1] - rho[0], zeta[1] - zeta[0]])
        tangent /= np.linalg.norm(tangent)
        # A profile flaring outward at its base would run into the axis if continued
        # backwards; its wall drops straight down the axis instead.
        self.base_tangent = tangent if tangent[0] <= 0.0 else np.array([0.0, 1.0])
        self.phi = np.linspace(0.0, 2.0 * math.pi, samples, endpoint=False)
        #: Seam turn from the rim to the crown (module docstring, *Crown*), set below.
        self._twist: tuple[FloatArray, FloatArray, float, float] | None = None
        #: The moved cap: its plane (point, normal) and the top of the skin on every
        #: meridian (physical angles ``phi``, path positions), set below.
        self._cap: tuple[FloatArray, FloatArray, FloatArray] | None = None
        #: A shaped crown (ADR-0054): its outline, meeting point and the top of the skin
        #: on every meridian; set below.
        self._crown: _ShapedCap | None = None
        self._crown_mesh: tuple[FloatArray, IntArray, list[int], FloatArray] | None = None
        self._crown_flat: Any = None
        self.u0 = self._footprint(self.phi)
        if shaped:
            self._crown = self._crown_section(primitive)
        elif moved:
            self._cap = self._cap_section(primitive)
        if twisted(primitive):
            rim = seam_angles(primitive)
            delta = crown_seam_angles(primitive) - rim
            u_start = float(self.u0.max())
            u_end = self.top_min()
            if u_end - u_start < 0.1 * self.total:
                raise PrimitiveError(
                    f"{primitive.name}: too little skin above the footprint to turn the seams "
                    "to the crown angles; keep the crown seams as at the rim, or raise the shape"
                )
            self._twist = (rim[:-1], delta[:-1], u_start, u_end)

    # -- crown: seam turn and moved cap -------------------------------------------------

    def _ramp(self, u: FloatArray) -> FloatArray:
        r"""How far the seams have turned at path position ``u``: :math:`g = f^2(3 - 2f)`,
        :math:`f` the position between the highest footprint point (0) and the lowest
        top of the skin (1); 0 below, 1 above."""
        assert self._twist is not None
        _, _, lo, hi = self._twist
        f = np.clip((np.asarray(u, float) - lo) / (hi - lo), 0.0, 1.0)
        out: FloatArray = f * f * (3.0 - 2.0 * f)
        return out

    def phys(self, u: FloatArray, psi: FloatArray) -> FloatArray:
        r"""Angle round the axis (rad) of seam coordinate ``psi`` at path position ``u``:
        :math:`\phi = \psi + \delta(\psi)\,g(u)`, with :math:`\delta` the crown angle minus
        the rim angle, linear between the seams (so the seams of the pieces are the
        lines :math:`\psi` = const, each turning from its rim to its crown angle)."""
        psi = np.asarray(psi, float)
        if self._twist is None:
            return psi
        rim, delta, _, _ = self._twist
        d = np.interp(psi, rim, delta, period=2.0 * math.pi)
        out: FloatArray = psi + d * self._ramp(u)
        return out

    def crown_phys(self, psi: FloatArray) -> FloatArray:
        """Angle round the axis (rad) where seam coordinate ``psi`` meets the top."""
        psi = np.asarray(psi, float)
        if self._twist is None:
            return psi
        rim, delta, _, _ = self._twist
        out: FloatArray = psi + np.interp(psi, rim, delta, period=2.0 * math.pi)
        return out

    def top_at(self, psi: FloatArray) -> FloatArray:
        """Path position of the top of the skin (the cap's edge or the tip) on seam
        coordinate ``psi``, m."""
        psi = np.asarray(psi, float)
        top = self._top
        if top is None:
            return np.full(np.shape(psi), self.total)
        out: FloatArray = np.interp(
            np.mod(self.crown_phys(psi), 2.0 * math.pi), self.phi, top, period=2.0 * math.pi
        )
        return out

    @property
    def _top(self) -> FloatArray | None:
        """Path position of the cap's edge on the meridians ``phi`` (a moved or shaped
        cap), m; None for a circle round the tip (or no cap)."""
        if self._crown is not None:
            return self._crown.top
        return None if self._cap is None else self._cap[2]

    def top_min(self) -> float:
        """Lowest path position of the top of the skin, m."""
        top = self._top
        return self.total if top is None else float(top.min())

    def _normal(self, u: float, phi: float) -> FloatArray:
        h = 1e-6 * max(self.total_full, 1e-3)
        du = (
            self.at_u(np.array([u + h]), np.array([phi]))[0]
            - self.at_u(np.array([u - h]), np.array([phi]))[0]
        )
        dp = (
            self.at_u(np.array([u]), np.array([phi + 1e-6]))[0]
            - self.at_u(np.array([u]), np.array([phi - 1e-6]))[0]
        )
        n = np.cross(dp, du)
        out: FloatArray = n / np.linalg.norm(n)
        return out

    # -- shaped crown (ADR-0054) -------------------------------------------------------

    def _point(self, u: FloatArray, phi: FloatArray) -> FloatArray:
        """Points of the pointed skin at path positions ``u`` on physical meridians
        ``phi`` (no seam turn), m."""
        u, phi = np.broadcast_arrays(np.asarray(u, float), np.asarray(phi, float))
        rho, zeta = self._rz(u.ravel())
        radial = np.cos(phi.ravel())[:, None] * self.b1 + np.sin(phi.ravel())[:, None] * self.b2
        out: FloatArray = self.base + rho[:, None] * radial + zeta[:, None] * self.axis
        return out

    def plan(self, points: FloatArray) -> FloatArray:
        """Plan coordinates (across towards the next gore, up the tape) of 3D points seen
        from above the shape, from its axis, m."""
        rel = np.asarray(points, float).reshape(-1, 3) - self.base
        return np.column_stack([-(rel @ self.b2), rel @ self.b1])

    def _crown_section(self, primitive: RevolvedPrimitive) -> _ShapedCap:
        r"""Where the shaped cap's prism cuts every meridian (module docstring of
        :mod:`envelopelab.features.crown`): the crossing nearest the tip of
        :math:`r(\theta) - |\mathbf{q}|`, bisected to :data:`ROOT_TOLERANCE`."""
        name = primitive.name
        shape = getattr(primitive, "crown", None)
        assert shape is not None
        shift = float(getattr(primitive, "cap_shift", 0.0))
        if shift >= self.total_full:
            raise PrimitiveError(f"{name}: the meeting point is further down than the skin")
        point = self._point(
            np.array([self.total_full - shift]),
            np.array([float(getattr(primitive, "cap_direction", 0.0))]),
        )[0]
        centre = self.plan(point[None])[0]
        footprint = self.plan(self._point(self.u0, self.phi))
        try:
            outline = shape.outline(footprint)
        except CrownOutlineError as exc:
            raise PrimitiveError(f"{name}: {exc}") from exc

        def inside(u: FloatArray, phi: FloatArray) -> FloatArray:
            q = self.plan(self._point(u, phi)) - centre
            out: FloatArray = outline.inside(q[:, 0], q[:, 1]).reshape(np.shape(u))
            return out

        u = np.linspace(float(self.u0.max()), self.total_full, 801)
        uu, pp = np.meshgrid(u, self.phi)
        f = inside(uu, pp)
        if np.any(f[:, -1] <= 0.0):
            raise PrimitiveError(
                f"{name}: the crown outline does not cover the tip; make it larger or move "
                "where the panels meet towards the tip"
            )
        if np.any(f[:, 0] >= 0.0):
            raise PrimitiveError(
                f"{name}: the crown outline reaches the footprint; make it smaller"
            )
        outside = f <= 0.0
        last = outside.shape[1] - 1 - np.argmax(outside[:, ::-1], axis=1)
        lo, hi = u[last], u[last + 1]
        while float(np.max(hi - lo)) > ROOT_TOLERANCE:
            mid = 0.5 * (lo + hi)
            out = inside(mid, self.phi) <= 0.0
            lo = np.where(out, mid, lo)
            hi = np.where(out, hi, mid)
        return _ShapedCap(outline, centre, 0.5 * (lo + hi), point)

    def crown_mesh(self) -> tuple[FloatArray, IntArray, list[int], FloatArray]:
        """The shaped cap cut from the skin, m: vertices, triangles, its edge loop
        (increasing angle round the axis, starting at the top of seam 1) and the angle of
        every edge vertex round the axis (physical, rad). The edge holds every seam's top.
        """
        if self._crown_mesh is not None:
            return self._crown_mesh
        assert self._crown is not None
        prim = self.primitive
        crown_seams = np.mod(crown_seam_angles(prim)[:-1], 2.0 * math.pi)
        start = float(crown_seams[0])
        # The outline's corners lie on the meridians through them (seen from the axis):
        # the edge is sampled there too, so it keeps them (and its length).
        corners = self._crown.centre + self._crown.outline.points
        corner_phi = np.arctan2(-corners[:, 0], corners[:, 1])
        ang = np.mod(
            np.concatenate(
                [
                    start + np.linspace(0.0, 2.0 * math.pi, CROWN_RING, endpoint=False),
                    crown_seams,
                    corner_phi,
                ]
            )
            - start,
            2.0 * math.pi,
        )
        ang = np.asarray(start + np.unique(np.round(ang, 12)), dtype=np.float64)
        top = np.interp(np.mod(ang, 2.0 * math.pi), self.phi, self._crown.top, period=2.0 * math.pi)
        n = len(ang)
        rings = []
        for j in range(1, CROWN_RINGS + 1):
            s = j / CROWN_RINGS
            rings.append(self._point(self.total_full - s * (self.total_full - top), ang))
        x = np.vstack([self._point(np.array([self.total_full]), np.array([0.0])), *rings])
        tri = [[0, 1 + k, 1 + (k + 1) % n] for k in range(n)]
        for j in range(CROWN_RINGS - 1):
            a0, b0 = 1 + j * n, 1 + (j + 1) * n
            for k in range(n):
                k1 = (k + 1) % n
                tri += [[a0 + k, b0 + k, b0 + k1], [a0 + k, b0 + k1, a0 + k1]]
        loop = list(range(1 + (CROWN_RINGS - 1) * n, 1 + CROWN_RINGS * n))
        self._crown_mesh = (x, np.asarray(tri, dtype=np.int64), loop, ang)
        return self._crown_mesh

    def crown_flat(self) -> Any:
        """The shaped cap flattened (:class:`envelopelab.features.freeform._Panel`: its
        3D mesh, flat coordinates and edge loop ``top``), centred, the top of seam 1 on
        +x; its edge keeps every 3D edge length."""
        if self._crown_flat is not None:
            return self._crown_flat
        from envelopelab.features.builder import FeatureBuildError
        from envelopelab.features.freeform import _flatten, _Panel

        x, tri, loop, _ang = self.crown_mesh()
        try:
            flat = _flatten(
                self.primitive.name,
                "the cap",
                x,
                tri,
                loop,
                (loop + loop[:1],),
                (loop[0], loop[len(loop) // 2]),
            )
        except FeatureBuildError as exc:
            raise PrimitiveError(str(exc)) from exc
        flat -= flat[loop].mean(axis=0)
        c, s = flat[loop[0]] / np.linalg.norm(flat[loop[0]])
        flat = flat @ np.array([[c, s], [-s, c]]).T
        self._crown_flat = _Panel(x, tri, flat, [], [], [], 0.0, 2 * math.pi, top=loop)
        return self._crown_flat

    def crown_flat_at(self, points: FloatArray) -> FloatArray:
        """Flat positions on the cap's edge of 3D edge points (by angle round the axis), m."""
        x, _tri, loop, ang = self.crown_mesh()
        cap = self.crown_flat()
        rel = np.asarray(points, float).reshape(-1, 3) - self.base
        a = np.arctan2(rel @ self.b2, rel @ self.b1)
        a = ang[0] + np.mod(a - ang[0], 2.0 * math.pi)
        edge = cap.flat[loop]
        return np.column_stack(
            [np.interp(a, ang, edge[:, k], period=2.0 * math.pi) for k in range(2)]
        )

    def _cap_section(
        self, primitive: RevolvedPrimitive
    ) -> tuple[FloatArray, FloatArray, FloatArray]:
        r"""The moved cap's plane and where it cuts every meridian.

        The cap's centre :math:`\mathbf{P}` is the skin point ``cap_shift`` down the
        meridian ``cap_direction`` from the tip; its plane is square to the skin's normal
        :math:`\mathbf{n}` there, a depth :math:`d` (the centred cap's, from the tip to its
        plane along the axis) below it: :math:`(\mathbf{x} - \mathbf{P})\cdot\mathbf{n} = -d`.
        On every meridian the top of the skin is the plane's crossing nearest the tip.
        """
        name = primitive.name
        shift = float(getattr(primitive, "cap_shift", 0.0))
        if shift >= self.total_full:
            raise PrimitiveError(f"{name}: the cap is moved further than the skin is long")
        u_p = self.total_full - shift
        phi_p = float(getattr(primitive, "cap_direction", 0.0))
        point = self.at_u(np.array([u_p]), np.array([phi_p]))[0]
        normal = self._normal(u_p, phi_p)
        if float(normal @ self.axis) <= 0.0:
            normal = -normal
        depth = float(self.zeta_m[-1] - np.interp(self.total, self.sigma, self.zeta_m))
        origin = point - depth * normal
        u = np.linspace(float(self.u0.max()), self.total_full, 801)
        uu, pp = np.meshgrid(u, self.phi)
        f = ((self.at_u(uu, pp) - origin) @ normal).reshape(uu.shape)
        if np.any(f[:, -1] <= 0.0):
            raise PrimitiveError(
                f"{name}: the moved cap no longer covers the tip; move it less or make it "
                "larger (the panels must meet round it)"
            )
        if np.any(f[:, 0] >= 0.0):
            raise PrimitiveError(f"{name}: the moved cap reaches the footprint; move it less")
        below = f < 0.0
        last = below.shape[1] - 1 - np.argmax(below[:, ::-1], axis=1)
        lo, hi = u[last], u[last + 1]
        while float(np.max(hi - lo)) > ROOT_TOLERANCE:
            mid = 0.5 * (lo + hi)
            out = ((self.at_u(mid, self.phi) - origin) @ normal) >= 0.0
            hi = np.where(out, mid, hi)
            lo = np.where(out, lo, mid)
        return origin, normal, 0.5 * (lo + hi)

    def cap_frame(self) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
        """The cap's plane: its centre, two directions in it and its normal (outward), m.
        A centred cap lies square to the axis, its directions ``b1``, ``b2``."""
        if self._cap is None:
            origin = self.base + float(np.interp(self.total, self.sigma, self.zeta_m)) * self.axis
            return origin, self.b1, self.b2, self.axis
        origin, normal, _ = self._cap
        e1 = self.b1 - (self.b1 @ normal) * normal
        e1 = e1 / np.linalg.norm(e1)
        return origin, e1, np.cross(normal, e1), normal

    def cap_xy(self, points: FloatArray) -> FloatArray:
        """Points on the cap's plane in its own coordinates, m (the flat cap piece)."""
        origin, e1, e2, _ = self.cap_frame()
        rel = np.asarray(points, float) - origin
        return np.column_stack([rel @ e1, rel @ e2])

    def cap_rise(self, xy: FloatArray) -> FloatArray:
        """Height of the whole (pointed) skin above the moved cap's plane at plane points
        ``xy`` inside the cap, m: where a node of the cap starts before the solve."""
        origin, e1, e2, n = self.cap_frame()
        q = origin + np.outer(xy[:, 0], e1) + np.outer(xy[:, 1], e2)
        # The top of the meridian, from the cap ring on (zeta increasing to the tip).
        start = int(np.searchsorted(self.sigma, self.top_min() * 0.98))
        z_top, r_top = self.zeta_m[start:], self.rho_m[start:]
        order = np.argsort(z_top)

        def inside(h: FloatArray) -> FloatArray:
            p = q + h[:, None] * n
            rel = p - self.base
            z = rel @ self.axis
            r = np.linalg.norm(rel - np.outer(z, self.axis), axis=1)
            surf = np.interp(z, z_top[order], r_top[order], right=0.0)
            out: FloatArray = surf - r
            return out

        lo = np.zeros(len(q))
        hi = np.full(len(q), self.total_full)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            ok = inside(mid) > 0.0
            lo = np.where(ok, mid, lo)
            hi = np.where(ok, hi, mid)
        out: FloatArray = 0.5 * (lo + hi)
        return out

    # Path along one skin meridian: u < 0 on the continuation below the base circle.
    def _rz(self, u: FloatArray) -> tuple[FloatArray, FloatArray]:
        below = u < 0.0
        rho = np.where(
            below,
            self.rho_m[0] + u * self.base_tangent[0],
            np.interp(u, self.sigma, self.rho_m),
        )
        zeta = np.where(below, u * self.base_tangent[1], np.interp(u, self.sigma, self.zeta_m))
        return rho, zeta

    def at_u(self, u: FloatArray, phi: FloatArray) -> FloatArray:
        """3D points at path positions ``u`` (m) on seam coordinates ``phi`` (rad; the
        angle round the axis, turned towards the crown when the seams turn)."""
        u, phi = np.broadcast_arrays(np.asarray(u, float), np.asarray(phi, float))
        rho, zeta = self._rz(u.ravel())
        ph = phi.ravel() if self._twist is None else self.phys(u.ravel(), phi.ravel())
        radial = np.cos(ph)[:, None] * self.b1 + np.sin(ph)[:, None] * self.b2
        out: FloatArray = self.base + rho[:, None] * radial + zeta[:, None] * self.axis
        return out

    def _footprint(self, phi: FloatArray) -> FloatArray:
        name = self.primitive.name
        reach = 2.0 * max(float(self.rho_m[0]), self.total)
        # The grid only brackets the crossing (and detects a second one); bisection then
        # finds it to ROOT_TOLERANCE, so a coarse grid gives the same footprint.
        u = np.linspace(-reach, self.total, FOOTPRINT_GRID)
        uu, pp = np.meshgrid(u, phi)
        sd = self.surface.signed_distance(self.at_u(uu, pp)).reshape(uu.shape)
        inside = sd < 0.0
        if not np.all(inside.any(axis=1)):
            raise PrimitiveError(
                f"{name}: the skin does not reach the envelope; the base is too large for "
                "the local envelope curvature"
            )
        if np.any(sd[:, -1] <= 0.0):
            raise PrimitiveError(f"{name}: the tip lies inside the envelope; reduce the lean")
        last = inside.shape[1] - 1 - np.argmax(inside[:, ::-1], axis=1)
        # The footprint is where the stretch inside the envelope that ends at ``last``
        # leaves it. Below that stretch the search line may have left the envelope again
        # through its far side (a long or leaning shape near the crown): those crossings
        # are not the shape's. When the line starts inside (start -1), every crossing
        # counts, as before.
        idx = np.arange(inside.shape[1])
        start = np.where(~inside & (idx[None, :] < last[:, None]), idx[None, :], -1).max(axis=1)
        flips = np.diff(inside.astype(np.int8), axis=1) != 0
        crossings = np.sum(flips & (idx[None, :-1] > start[:, None]), axis=1)
        if np.any(crossings > 1):
            raise PrimitiveError(
                f"{name}: the skin touches the envelope again; reduce the lean or the size"
            )
        lo, hi = u[last], u[last + 1]
        while float(np.max(hi - lo)) > ROOT_TOLERANCE:
            mid = 0.5 * (lo + hi)
            out = self.surface.signed_distance(self.at_u(mid, phi)) > 0.0
            hi = np.where(out, mid, hi)
            lo = np.where(out, lo, mid)
        u0: FloatArray = 0.5 * (lo + hi)
        if np.any(u0 >= self.total):
            raise PrimitiveError(f"{name}: the footprint reaches the tip")
        return u0

    def u0_at(self, phi: FloatArray) -> FloatArray:
        """Footprint path position on meridians ``phi`` (rad), m (periodic interpolation)."""
        out: FloatArray = np.interp(
            np.mod(phi, 2.0 * math.pi), self.phi, self.u0, period=2.0 * math.pi
        )
        return out

    def u_of(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        """Path position of skin parameter ``t`` in [0, 1] on meridians ``phi``, m."""
        u0 = self.u0_at(phi)
        top = self.total if self._top is None else self.top_at(phi)
        out: FloatArray = u0 + np.asarray(t, float) * (top - u0)
        return out

    def at(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        """3D skin points at parameters ``(t, phi)``, m."""
        t, phi = np.broadcast_arrays(np.asarray(t, float), np.asarray(phi, float))
        return self.at_u(self.u_of(t.ravel(), phi.ravel()), phi.ravel())

    def rim_points(self, phi: FloatArray) -> FloatArray:
        """Footprint points at angles ``phi`` round the axis (rad), m."""
        phi = np.asarray(phi, float)
        return self.at(np.zeros(len(phi)), phi)

    def factory(self, design: PrimitiveDesign, host: HostSurface) -> _SkinFactory:
        """Skin factory of the sub-model (see :func:`primitive_appendage`)."""
        return _SkinFactory(design, host)

    def max_height(self) -> float:
        t, ph = np.meshgrid(np.linspace(0.0, 1.0, 81), self.phi[::4])
        return float(self.surface.signed_distance(self.at(t, ph)).max())


class _Band:
    """One tier of the skin: from the footprint (``lo`` None) or a split up to the next
    split or the top (``hi`` None), with the skin's interface. A split is a path position
    (a circle, m) or a function of the meridian angle (a split that follows the
    footprint or is set per seam, ADR-0070). Its parameter ``t`` runs from 0 on the lower
    edge to 1 on the upper edge."""

    def __init__(
        self,
        skin: _Skin,
        lo: float | Callable[[FloatArray], FloatArray] | None,
        hi: float | Callable[[FloatArray], FloatArray] | None,
        tier: int,
    ) -> None:
        self.skin = skin
        self._lo, self._hi, self.tier = lo, hi, tier
        #: The top band of a skin with a moved cap ends on the cap's edge, not a circle.
        self.to_top = hi is None and skin._top is not None

    @staticmethod
    def _value(edge: float | Callable[[FloatArray], FloatArray], phi: FloatArray) -> FloatArray:
        if callable(edge):
            return np.asarray(edge(np.asarray(phi, float)), dtype=np.float64)
        return np.full(np.shape(phi), float(edge))

    def u0_at(self, phi: FloatArray) -> FloatArray:
        """Path position of the lower edge on meridians ``phi`` (rad), m."""
        if self._lo is None:
            return self.skin.u0_at(phi)
        return self._value(self._lo, phi)

    def hi_at(self, phi: FloatArray) -> FloatArray:
        """Path position of the upper edge on meridians ``phi``, m."""
        if self.to_top:
            return self.skin.top_at(phi)
        if self._hi is None:
            return np.full(np.shape(phi), self.skin.total)
        return self._value(self._hi, phi)

    def rise(self, phi_a: float, phi_b: float, upper: bool) -> float:
        """How far the lower (or upper) edge rises between two meridians, m."""
        ph = np.linspace(phi_a, phi_b, 97)
        u = self.hi_at(ph) if upper else self.u0_at(ph)
        return float(np.max(u) - np.min(u))

    def u_of(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        """Path position of band parameter ``t`` in [0, 1] on meridians ``phi``, m."""
        u0 = self.u0_at(phi)
        out: FloatArray = u0 + np.asarray(t, float) * (self.hi_at(phi) - u0)
        return out

    def t_of(self, u: FloatArray, phi: FloatArray) -> FloatArray:
        """Band parameter of path positions ``u`` (m) on meridians ``phi``."""
        u0 = self.u0_at(phi)
        out: FloatArray = (np.asarray(u, float) - u0) / (self.hi_at(phi) - u0)
        return out

    def at(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        """3D points at band parameters ``(t, phi)``, m."""
        t, phi = np.broadcast_arrays(np.asarray(t, float), np.asarray(phi, float))
        return self.skin.at_u(self.u_of(t.ravel(), phi.ravel()), phi.ravel())


def split_curve(
    primitive: RevolvedPrimitive, skin: _Skin, i: int
) -> float | Callable[[FloatArray], FloatArray]:
    r"""Path position of split ``i`` (m): a constant for a circle, else a function of the
    meridian angle, :math:`u_0(\phi) + f(\phi)\,(u_{top}(\phi) - u_0(\phi))`
    (:func:`split_shares`, ADR-0070)."""
    if split_line(primitive, i).kind == "circle":
        return float(primitive.splits[i]) * skin.total

    def curve(phi: FloatArray) -> FloatArray:
        u0 = skin.u0_at(phi)
        top = skin.top_at(phi) if skin._top is not None else np.full(np.shape(phi), skin.total)
        out: FloatArray = u0 + split_shares(primitive, i, phi) * (top - u0)
        return out

    return curve


def _bands(skin: _Skin, primitive: RevolvedPrimitive) -> list[_Band]:
    """The tiers of the skin from the footprint up, cut at the horizontal splits."""
    cuts = [split_curve(primitive, skin, i) for i in range(len(primitive.splits))]
    lows: list[Any] = [None, *cuts]
    highs: list[Any] = [*cuts, None]
    return [_Band(skin, lo, hi, i) for i, (lo, hi) in enumerate(zip(lows, highs, strict=True))]


class _Piece:
    """Development of one skin piece between meridians ``phi_a < phi_b`` of a tier."""

    tier = 0
    index = 0  # position round the axis, from 0

    def __init__(self, skin: _Band, phi_a: float, phi_b: float) -> None:
        self.skin = skin
        self.phi_a, self.phi_b = phi_a, phi_b
        self.phi_c = 0.5 * (phi_a + phi_b)

    def flat(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        raise NotImplementedError

    def inverse(self, xy: FloatArray) -> tuple[FloatArray, FloatArray]:
        raise NotImplementedError


def _newton_step(jac: FloatArray, f: FloatArray) -> FloatArray:
    """Newton step for ``jac @ step = f`` (least squares when the Jacobian is singular)."""
    # Explicit float64: numpy's stubs type these as floating[Any] on some versions.
    try:
        out: FloatArray = np.asarray(np.linalg.solve(jac, f), dtype=np.float64)
    except np.linalg.LinAlgError:
        out = np.asarray(np.linalg.lstsq(jac, f, rcond=None)[0], dtype=np.float64)
    return out


class _GorePiece(_Piece):
    """Classic gore flattening with sewn-edge equalisation (see module docstring)."""

    def __init__(self, skin: _Band, phi_a: float, phi_b: float, n_t: int = 161, n_w: int = 49):
        super().__init__(skin, phi_a, phi_b)
        self.t = np.linspace(0.0, 1.0, n_t)
        self.ph = np.linspace(phi_a, phi_b, n_w)
        tt, pp = np.meshgrid(self.t, self.ph, indexing="ij")
        self._params_grid = np.column_stack([tt.ravel(), pp.ravel()])
        grid = skin.at(tt, pp).reshape(n_t, n_w, 3)
        centre = skin.at(self.t, np.full(n_t, self.phi_c))
        y = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(centre, axis=0), axis=1))])
        arc = np.concatenate(
            [np.zeros((n_t, 1)), np.cumsum(np.linalg.norm(np.diff(grid, axis=1), axis=2), axis=1)],
            axis=1,
        )
        mid = np.array([np.interp(self.phi_c, self.ph, a) for a in arc])
        self.classic = np.stack(
            [arc - mid[:, None], np.broadcast_to(y[:, None], arc.shape)], axis=2
        )
        self.seam_3d = (_length(grid[:, 0]), _length(grid[:, -1]))
        self.stretch = (0.0, 0.0)
        self._set(self.classic)

    def _set(self, xy: FloatArray) -> None:
        from scipy.interpolate import RegularGridInterpolator

        self.xy = xy
        self._forward = RegularGridInterpolator(
            (self.t, self.ph), xy, bounds_error=False, fill_value=None
        )
        self._distinct: tuple[FloatArray, FloatArray] | None = None

    def _inverse_table(self) -> tuple[FloatArray, FloatArray]:
        """Distinct flat grid points (m) and their ``(t, phi)``, for :meth:`inverse`.

        Made on first use: most pieces are never looked up backwards, and sorting the
        grid took half the time of placing a dome.
        """
        if self._distinct is None:
            flat_pts = self.xy.reshape(-1, 2)
            _, first = np.unique(np.round(flat_pts, 10), axis=0, return_index=True)
            self._distinct = flat_pts[first], self._params_grid[first]
        return self._distinct

    def edge_lengths(self) -> tuple[float, float]:
        """Flat lengths of the left and right seam edges, m."""
        return _length(self.xy[:, 0]), _length(self.xy[:, -1])

    def equalise(self, left: float, right: float) -> None:
        r"""Shear and stretch the gore to the given seam edge lengths (m).

        :math:`x' = x + \kappa y,\ y' = (1 + \alpha) y`: the shear lengthens one edge and
        shortens the other (area unchanged), the stretch changes both. The rim stays on
        :math:`y = 0` and the apex stays one point. :math:`\alpha, \kappa` are found by
        Newton iteration on the two edge lengths. Where the seams do not close in on
        each other (a band of a gore whose seams turn towards the crown, ADR-0049) the
        shear lengthens both alike; one side is then stretched more than the other,
        :math:`y' = (1 + \alpha + \gamma x / X)\,y` (:math:`X` the half width), solved
        with :math:`\kappa` by least-norm Gauss-Newton steps.
        """
        x, y = self.classic[..., 0], self.classic[..., 1]

        def warp(c: FloatArray) -> FloatArray:
            return np.stack([x + c[1] * y, y * (1.0 + c[0])], axis=2)

        def lengths(c: FloatArray) -> FloatArray:
            w = warp(c)
            return cast(FloatArray, np.array([_length(w[:, 0]), _length(w[:, -1])]) - (left, right))

        c = np.zeros(2)
        for _ in range(20):
            f = lengths(c)
            if float(np.abs(f).max()) < 1e-10:
                break
            jac = np.column_stack(
                [
                    (lengths(c + h) - f) / 1e-7
                    for h in (np.array([1e-7, 0.0]), np.array([0.0, 1e-7]))
                ]
            )
            c = c - _newton_step(jac, f)
        if float(np.abs(lengths(c)).max()) <= 1e-6:
            self.stretch = (float(c[0]), float(c[1]))
            self._set(warp(c))
            return
        # Seams that do not close in on each other (a band of a gore whose seams turn
        # towards the crown) are not told apart by the shear: one side is then lengthened
        # more than the other, y' = y (1 + alpha + gamma x / X).
        width = max(float(np.abs(x).max()), 1e-9)

        def keystone(c: FloatArray) -> FloatArray:
            return np.stack([x + c[1] * y, y * (1.0 + c[0] + c[2] * x / width)], axis=2)

        def lengths3(c: FloatArray) -> FloatArray:
            w = keystone(c)
            return cast(FloatArray, np.array([_length(w[:, 0]), _length(w[:, -1])]) - (left, right))

        c3 = np.zeros(3)
        for _ in range(40):
            f = lengths3(c3)
            if float(np.abs(f).max()) < 1e-10:
                break
            jac = np.column_stack([(lengths3(c3 + h) - f) / 1e-7 for h in np.eye(3) * 1e-7])
            c3 = c3 - np.linalg.lstsq(jac, f, rcond=None)[0]
        if float(np.abs(lengths3(c3)).max()) > 1e-6:
            raise PrimitiveError(
                "a gore cannot be laid flat with its true seam lengths; the seams turn too "
                "sharply towards the crown (keep the crown layout closer to the rim's, or "
                "add gores)"
            )
        self.stretch = (float(c3[0]), float(c3[1]))
        self._set(keystone(c3))

    def flat(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        t, phi = np.broadcast_arrays(np.asarray(t, float), np.asarray(phi, float))
        out: FloatArray = self._forward(np.column_stack([t.ravel(), phi.ravel()]))
        return out

    def inverse(self, xy: FloatArray) -> tuple[FloatArray, FloatArray]:
        from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator

        pts, params = self._inverse_table()
        val = LinearNDInterpolator(pts, params)(xy)
        bad = np.isnan(val).any(axis=1)
        if bad.any():
            val[bad] = NearestNDInterpolator(pts, params)(xy[bad])
        return val[:, 0], val[:, 1]


class _ClippedGore(_Piece):
    """A gore with a slanted edge: under a moved cap (its top) or on the footprint of a
    leaning shape (its bottom). It is developed as a classic gore (rows on the skin's
    parallels) from the lowest to the highest point of its edges and cut along them.

    A slanted edge crosses the gore's parallels; laying the band's own rows (which end on
    that edge) straight across, as :class:`_GorePiece` does, would misplace the cloth
    there (on a leaning shape's footprint it loses cloth, more the more it leans), so the
    rows are the parallels :math:`u` = const instead and the edge is drawn on the
    developed gore where it lies.
    """

    def __init__(
        self,
        band: _Band,
        phi_a: float,
        phi_b: float,
        bottom: bool = False,
        top: bool | None = None,
    ) -> None:
        super().__init__(band, phi_a, phi_b)
        ph = np.linspace(phi_a, phi_b, 97)
        # A slanted top: under a moved cap, or a split that is not a circle (ADR-0070).
        self.top_clipped = band.to_top if top is None else top
        self.bottom_clipped = bottom
        u_max = float(np.max(band.hi_at(ph)))
        u_min = float(np.min(band.u0_at(ph)))
        self.inner_band = _Band(band.skin, u_min, u_max, band.tier)
        self.inner = _GorePiece(self.inner_band, phi_a, phi_b)
        #: A tier cut by a split that is not a circle (ADR-0070).
        self._split_tier = callable(band._lo) or callable(band._hi)
        # Both sides of every skin seam laid at the seam's true 3D length, edge to edge.
        t = np.linspace(0.0, 1.0, 241)
        self.seam_3d = tuple(_length(band.at(t, np.full(len(t), p))) for p in (phi_a, phi_b))
        self.stretch = self.inner.stretch

    def _inner_t(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        u = self.skin.u_of(t, phi)
        out: FloatArray = self.inner_band.t_of(u, phi)
        return out

    def equalise(self, left: float, right: float) -> None:
        r"""Shear, stretch and widen the developed gore so that its seam edges and its
        slanted edges have their true 3D lengths (m).

        Under a slanted top only (a moved cap) as before:
        :math:`x' = x\,(1 + \beta (y/Y)^2) + \kappa y,\ y' = (1 + \alpha + \gamma x/X)\,y`
        (:math:`X, Y` the developed half width and height; :math:`\alpha, \kappa,
        \gamma` as in :meth:`_GorePiece.equalise`; :math:`\beta` makes the cap's edge as
        long as the flat cap's edge it is sewn to), by Gauss-Newton iteration with
        least-norm steps on the three lengths.

        With a slanted bottom (a leaning shape's footprint) the gore is stretched and
        sheared like an upright gore and widened towards the footprint,
        :math:`x' = x\,(1 + \beta (y/Y)^2 + \delta (1 - y/Y)^2) + \kappa y,\
        y' = (1 + \alpha)\,y` (:math:`\beta` only when the top is slanted too): the seams
        and the footprint, sewn to the line on the envelope, get their true lengths, and
        the top stays straight, so a top on a parallel keeps its true length (it is sewn
        to the next tier or a cap). Newton iteration on as many lengths as unknowns.

        In a tier cut by a split that is not a circle (ADR-0070) the widenings grow
        towards each edge along the tier itself: :math:`y/Y` is replaced by the tier's
        own parameter :math:`t` (0 on its lower edge, 1 on its upper edge), so a thin
        tier whose two edges slant alike keeps the two widenings apart; a keystone
        :math:`y' = (1 + \alpha + \gamma x/X)\,y` lets its two seams differ in length,
        and the one more unknown than lengths is solved by least-norm Gauss-Newton steps.
        """
        inner = self.inner
        x, y = inner.classic[..., 0], inner.classic[..., 1]
        height = max(float(y.max()), 1e-9)
        width = max(float(np.abs(x).max()), 1e-9)
        up = y / height  # where the widenings grow from the bottom to the top
        if self._split_tier:
            tt, pp = np.meshgrid(inner.t, inner.ph, indexing="ij")
            u = self.inner_band.u_of(tt.ravel(), pp.ravel())
            up = np.clip(self.skin.t_of(u, pp.ravel()), 0.0, 1.0).reshape(tt.shape)
        n = 241
        t = np.linspace(0.0, 1.0, n)
        ph = np.linspace(self.phi_a, self.phi_b, n)
        targets = [left, right]
        if self.top_clipped:
            targets.append(_length(self.skin.at(np.ones(n), ph)))
        if self.bottom_clipped:
            targets.append(_length(self.skin.at(np.zeros(n), ph)))
        target = np.array(targets)

        def warp(c: FloatArray) -> FloatArray:
            if not self.bottom_clipped:  # stretch, shear, top widening, keystone
                return np.stack(
                    [
                        x * (1.0 + c[2] * up**2) + c[1] * y,
                        y * (1.0 + c[0] + c[3] * x / width),
                    ],
                    axis=2,
                )
            widen = c[-1] * (1.0 - up) ** 2  # stretch, shear, [top], [keystone], bottom
            if self.top_clipped:
                widen = widen + c[2] * up**2
            # A split tier's seams can differ in length more than the shear allows: a
            # keystone stretches one side more than the other.
            key = c[-2] * x / width if self._split_tier else 0.0
            return np.stack([x * (1.0 + widen) + c[1] * y, y * (1.0 + c[0] + key)], axis=2)

        def lengths(c: FloatArray) -> FloatArray:
            inner._set(warp(c))
            got = [
                _length(self.flat(t, np.full(n, self.phi_a))),
                _length(self.flat(t, np.full(n, self.phi_b))),
            ]
            if self.top_clipped:
                got.append(_length(self.flat(np.ones(n), ph)))
            if self.bottom_clipped:
                got.append(_length(self.flat(np.zeros(n), ph)))
            out: FloatArray = np.array(got) - target
            return out

        size = len(targets) + int(self._split_tier) if self.bottom_clipped else 4
        c = np.zeros(size)
        for _ in range(40):
            f = lengths(c)
            if float(np.abs(f).max()) < 1e-9:
                break
            jac = np.column_stack([(lengths(c + h) - f) / 1e-7 for h in np.eye(size) * 1e-7])
            if self.bottom_clipped and not self._split_tier:
                c = c - _newton_step(jac, f)
            else:
                c = c - np.linalg.lstsq(jac, f, rcond=None)[0]
        if float(np.abs(lengths(c)).max()) > 1e-6:
            raise PrimitiveError(
                "a gore with a slanted edge (under a moved cap, or on a leaning shape's "
                "footprint) cannot be laid flat with its true seam and edge lengths; move "
                "the cap less, lean the shape less or add gores"
            )
        inner._set(warp(c))
        inner.stretch = (float(c[0]), float(c[1]))
        self.stretch = inner.stretch
        self.widening = float(c[2]) if self.top_clipped else 0.0

    def flat(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        t, phi = np.broadcast_arrays(np.asarray(t, float), np.asarray(phi, float))
        return self.inner.flat(self._inner_t(t.ravel(), phi.ravel()), phi.ravel())

    def inverse(self, xy: FloatArray) -> tuple[FloatArray, FloatArray]:
        ti, phi = self.inner.inverse(xy)
        u = self.inner_band.u_of(ti, phi)
        return np.clip(self.skin.t_of(u, phi), 0.0, 1.0), phi


class _ConePiece(_Piece):
    """Exact development of a frustum (or cylinder) panel about its apex."""

    def __init__(self, skin: _Band, phi_a: float, phi_b: float) -> None:
        super().__init__(skin, phi_a, phi_b)
        whole = skin.skin
        r_b, r_t = float(whole.rho_m[0]), float(whole.rho_m[-1])
        slant = whole.total
        self.sin_g = (r_b - r_t) / slant
        self.cyl = self.sin_g < 1e-9
        self.d_base = 0.0 if self.cyl else r_b / self.sin_g
        self.radius = r_b
        self.shift = 0.0
        rim = self.flat(np.zeros(181), np.linspace(phi_a, phi_b, 181))
        self.shift = float(rim[:, 1].min())

    def flat(self, t: FloatArray, phi: FloatArray) -> FloatArray:
        t, phi = np.broadcast_arrays(np.asarray(t, float), np.asarray(phi, float))
        t, phi = t.ravel(), phi.ravel()
        u = self.skin.u_of(t, phi)
        if self.cyl:
            return np.column_stack([self.radius * (phi - self.phi_c), u - self.shift])
        d = self.d_base - u
        a = (phi - self.phi_c) * self.sin_g
        return np.column_stack([d * np.sin(a), self.d_base - d * np.cos(a) - self.shift])

    def inverse(self, xy: FloatArray) -> tuple[FloatArray, FloatArray]:
        if self.cyl:
            phi = self.phi_c + xy[:, 0] / self.radius
            u = xy[:, 1] + self.shift
        else:
            yy = self.d_base - (xy[:, 1] + self.shift)
            d = np.hypot(xy[:, 0], yy)
            phi = self.phi_c + np.arctan2(xy[:, 0], yy) / self.sin_g
            u = self.d_base - d
        t = self.skin.t_of(u, phi)
        return np.clip(t, 0.0, 1.0), phi


# --------------------------------------------------------------------------------------
# Derivation
# --------------------------------------------------------------------------------------


def _axis_frame(
    surface: EnvelopeSurface, placement: Placement, s0: float, theta0: float
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    e_hoop, e_up, normal = surface.frame(s0, theta0)
    lam = math.radians(placement.lean_deg)
    psi = math.radians(placement.lean_toward_deg)
    axis = math.cos(lam) * normal + math.sin(lam) * (math.cos(psi) * e_up + math.sin(psi) * e_hoop)
    axis /= np.linalg.norm(axis)
    b1 = e_up - (e_up @ axis) * axis
    if np.linalg.norm(b1) < 1e-6:  # axis along the tape: start from the hoop direction
        b1 = e_hoop - (e_hoop @ axis) * axis
    b1 /= np.linalg.norm(b1)
    b2 = np.cross(axis, b1)
    return surface.point(np.array([s0]), np.array([theta0]))[0], axis, b1, b2


def _seams(primitive: Primitive) -> FloatArray:
    return seam_angles(primitive)


def _developable(primitive: Primitive) -> bool:
    """True for a straight frustum (a tube, or a revolved profile of one segment) whose
    seams run straight up it (not turned towards other crown angles)."""
    if twisted(primitive) or cap_moved(primitive) or shaped_crown(primitive):
        return False
    if isinstance(primitive, Tube):
        return True
    if (
        isinstance(primitive, Revolved)
        and len(primitive.profile) == 2
        and (primitive.curve is None or primitive.curve.is_straight(0))
    ):
        r_b, r_t = primitive.profile[0][0], primitive.profile[1][0]
        return r_b >= r_t
    return False


#: A footprint that rises more than this across a gore, m, is a slanted edge: the gore is
#: developed along true parallels and cut along it (:class:`_ClippedGore`; source:
#: assumed, the geometry tolerance: below it the straight-across rows misplace less).
FOOTPRINT_SLANT = 1e-3


def _footprint_slant(band: _Band, phi_a: float, phi_b: float) -> float:
    """How far the footprint rises across the gore between ``phi_a`` and ``phi_b`` (rad),
    along the skin's meridians, m."""
    u0 = band.u0_at(np.linspace(phi_a, phi_b, 97))
    return float(np.max(u0) - np.min(u0))


def _pieces(
    skin: _Skin, primitive: RevolvedPrimitive, slant: float = FOOTPRINT_SLANT
) -> list[_Piece]:
    """Every skin piece, tier by tier from the footprint up, round the axis in each; a
    gore whose footprint or top rises more than ``slant`` (m) across it is cut along it."""
    seams = _seams(primitive)
    pairs = list(zip(seams[:-1], seams[1:], strict=True))
    out: list[_Piece] = []
    for band in _bands(skin, primitive):
        tier: list[_Piece]
        if _developable(primitive):
            tier = [_ConePiece(band, float(a), float(b)) for a, b in pairs]
        else:
            gores: list[_GorePiece | _ClippedGore] = []
            for a, b in pairs:
                # A slanted bottom: a leaning shape's footprint, or a split that is not a
                # circle; a slanted top: a moved cap or such a split (ADR-0070).
                slanted = band.rise(float(a), float(b), upper=False) > slant
                top = band.to_top or band.rise(float(a), float(b), upper=True) > slant
                gores.append(
                    _ClippedGore(band, float(a), float(b), bottom=slanted, top=top)
                    if top or slanted
                    else _GorePiece(band, float(a), float(b))
                )
            # Both sides of every skin seam are laid at the seam's true 3D length.
            for g in gores:
                g.equalise(*g.seam_3d)
            tier = list(gores)
        for k, piece in enumerate(tier):
            piece.tier, piece.index = band.tier, k
        out += tier
    return out


def _piece_label(primitive: Primitive, k: int, tier: int = 0) -> str:
    """``<name>-G3`` (gore 3 of a dome or revolved shape) or ``<name>-P3`` (a panel); with
    horizontal splits the tier's letter follows, ``A`` at the rim: ``<name>-G3B``."""
    label = f"{primitive.name}-{'G' if primitive.kind in ('dome', 'revolved') else 'P'}{k + 1}"
    return label + (TIER_LETTERS[tier] if primitive.splits else "")


def _outline(piece: _Piece, n: int = 97) -> tuple[FloatArray, dict[str, FloatArray]]:
    t = np.linspace(0.0, 1.0, n)
    ph = np.linspace(piece.phi_a, piece.phi_b, n)
    rim = piece.flat(np.zeros(n), ph)
    right = piece.flat(t, np.full(n, piece.phi_b))
    top = piece.flat(np.ones(n), ph[::-1])
    left = piece.flat(t[::-1], np.full(n, piece.phi_a))
    edges = {"rim": rim, "right": right, "top": top, "left": left}
    ring = np.vstack([rim[:-1], right[:-1], top[:-1], left[:-1]])
    # A pointed tip (dome apex, horn point) is a single vertex.
    keep = np.ones(len(ring), bool)
    keep[1:] = np.linalg.norm(np.diff(ring, axis=0), axis=1) > 1e-9
    return ring[keep], edges


def _surface_area(skin: _Skin | _Band, piece: _Piece, n: int = 121) -> float:
    tt, pp = np.meshgrid(np.linspace(0, 1, n), np.linspace(piece.phi_a, piece.phi_b, n))
    g = skin.at(tt, pp).reshape(n, n, 3)
    a = g[1:, :-1] - g[:-1, :-1]
    b = g[:-1, 1:] - g[:-1, :-1]
    c = g[1:, 1:] - g[1:, :-1]
    d = g[1:, 1:] - g[:-1, 1:]
    return float(
        0.5 * np.linalg.norm(np.cross(a, b), axis=2).sum()
        + 0.5 * np.linalg.norm(np.cross(c, d), axis=2).sum()
    )


def _length(points: FloatArray) -> float:
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


def band_outline(surface: EnvelopeSurface, row: int, samples: int = 97) -> FloatArray:
    """Finished outline of the panel of a row (any gore), m, counter-clockwise.

    Lobe gores: the flat gore between the row's seams. Flat-chord rows: the cut panel,
    straight sides with the bowed seams (:class:`~envelopelab.geometry.gore.PanelRow`).
    """
    band = surface.rows[row]
    if band.rise is None:
        s = np.linspace(band.s_bottom, band.s_top, samples)
        right = np.column_stack([surface.half_width(s), s - band.s_bottom])
        return np.vstack([right, right[::-1] * np.array([-1.0, 1.0])])
    right = np.array([[band.half_bottom, 0.0], [band.half_top, band.rise]])
    top = bowed_seam(band.half_top, band.bow_top) + [0.0, band.rise]
    bottom = bowed_seam(band.half_bottom, -band.bow_bottom)[::-1]
    return np.vstack([right, top[1:-1], right[::-1] * np.array([-1.0, 1.0]), bottom[1:-1]])


def feed_hole_seam_clearance(
    surface: EnvelopeSurface, row: str, centre_xy: Sequence[float], radius: float
) -> float:
    """Distance from a feed hole's finished edge to the nearest finished seam of its panel.

    The panel is the row's finished outline (:func:`band_outline`: both gore seams and
    both row seams, in panel-pattern coordinates); the hole is a circle of ``radius``
    round ``centre_xy`` in the same coordinates.

    Parameters
    ----------
    surface : EnvelopeSurface
        Envelope.
    row : str
        Row label of the panel the hole is cut in.
    centre_xy : sequence of float
        Hole centre in panel-pattern coordinates, m.
    radius : float
        Finished hole radius, m.

    Returns
    -------
    float
        Clearance, m: negative when the hole reaches over a seam (or its centre is outside
        the panel).
    """
    from envelopelab.geometry.polygon import distance_to_polyline

    index = next(i for i, b in enumerate(surface.rows) if b.label == row)
    outline = band_outline(surface, index)
    centre = np.asarray(centre_xy, dtype=np.float64).reshape(1, 2)
    distance = float(distance_to_polyline(centre, outline, True)[0])
    if not bool(points_in_polygon(centre, outline)[0]):
        distance = -distance
    return distance - radius


def clear_feed_hole(
    design: PrimitiveDesign,
    s: float,
    theta: float,
    radius: float,
    required: float,
    step: float = 0.01,
) -> tuple[float, float] | None:
    """The nearest position of a feed hole, in the same envelope panel, clear of its seams.

    Candidate centres on a grid of about ``step`` across the panel (in tape position and
    across the gore) are kept when the hole's edge is at least ``required`` from every
    finished seam of the panel (:func:`feed_hole_seam_clearance`); the nearest of them (in
    the panel pattern) whose hole lies wholly inside the shape's footprint is returned.

    Parameters
    ----------
    design : PrimitiveDesign
        The placed shape the hole feeds.
    s, theta : float
        Tape position (m) and azimuth (rad) of the hole's centre now.
    radius : float
        Finished hole radius, m.
    required : float
        Least distance from the hole's edge to a seam, m.
    step : float
        Grid spacing, m.

    Returns
    -------
    (float, float) or None
        Tape position (m) and azimuth (rad) of the new centre, or None when no position
        in the panel is clear of the seams and inside the footprint.
    """
    from envelopelab.geometry.polygon import distance_to_polyline

    surface = design.surface
    n = surface.gore_count
    g0 = float(surface.gore_position(np.array([theta]))[0])
    g_centre = design.primitive.placement.gore - 0.5 + design.primitive.placement.across
    g0 = g_centre + ((g0 - g_centre + 0.5 * n) % n) - 0.5 * n
    cell = math.floor(g0)
    index = int(surface.row_index(np.array([s]))[0])
    band = surface.rows[index]
    outline = band_outline(surface, index)
    here = _panel_xy(surface, np.array([s]), np.array([g0]), cell, index)[0]
    width = 2.0 * float(surface.half_width(np.array([0.5 * (band.s_bottom + band.s_top)]))[0])
    ss = np.linspace(
        band.s_bottom, band.s_top, max(int((band.s_top - band.s_bottom) / step), 2) + 1
    )
    aa = np.linspace(0.0, 1.0, max(int(width / step), 2) + 1)
    grid_s, grid_a = np.meshgrid(ss, aa, indexing="ij")
    cand_s, cand_g = grid_s.ravel(), cell + grid_a.ravel()
    xy = _panel_xy(surface, cand_s, cand_g, cell, index)
    inside = points_in_polygon(xy, outline)
    clear = distance_to_polyline(xy, outline, True) - radius >= required
    ok = np.flatnonzero(inside & clear)
    if not len(ok):
        return None
    order = ok[np.argsort(np.linalg.norm(xy[ok] - here, axis=1))]
    loop = _chart(design, design.footprint_s, design.footprint_theta)
    ang = np.linspace(0.0, 2.0 * math.pi, 64, endpoint=False)
    ring = radius * np.column_stack([np.cos(ang), np.sin(ang)])
    for k in order:
        th = float(cand_g[k]) * surface.gore_angle
        centre = _chart(design, np.array([cand_s[k]]), np.array([th]))[0]
        if bool(points_in_polygon(centre + ring, loop).all()):
            return float(cand_s[k]), th
    return None


def _seam_clearance_checks(design: PrimitiveDesign, required: float) -> list[DesignCheck]:
    """Check *feed hole clear of seams* for every feed hole of a placed shape."""
    out = []
    for hole in design.feed_holes:
        clearance = feed_hole_seam_clearance(design.surface, hole.row, hole.centre_xy, hole.radius)
        ok = clearance >= required
        out.append(
            DesignCheck(
                "feed hole clear of seams",
                clearance,
                required,
                "m",
                "info" if ok else "error",
                f"feed hole of radius {hole.radius:.3f} m in gore {hole.gore} row {hole.row}: "
                f"{clearance * 1000:.0f} mm from its edge to the nearest seam of the panel "
                f"(at least {required * 1000:.0f} mm needed"
                + (")" if ok else "; move it into the panel)"),
            )
        )
    return out


def _panel_xy(
    surface: EnvelopeSurface, s: FloatArray, g: FloatArray, cell: int, row: int
) -> FloatArray:
    r"""Panel-pattern coordinates (m) of envelope points (tape position m, gore position).

    Lobe gores: :math:`x = 2\tau w(s)`, :math:`y = s - s_{row}`. Flat-chord rows: the
    point a fraction :math:`f` of the row's tape length up and :math:`\tau` across lies
    on the straight line between the sides at :math:`f`, blended between the bowed seams,
    :math:`y = (1-f)(-b_b q) + f(h + b_t q)`, :math:`q = 1 - (2\tau)^2`, so a point on
    a seam lands on the seam as cut.
    """
    across = g - cell - 0.5
    band = surface.rows[row]
    if band.rise is None:
        x = 2.0 * across * surface.half_width(s)
        return np.column_stack([x, s - band.s_bottom])
    f = np.clip((np.asarray(s, float) - band.s_bottom) / (band.s_top - band.s_bottom), 0.0, 1.0)
    half = band.half_bottom + f * (band.half_top - band.half_bottom)
    q = 1.0 - (2.0 * across) ** 2
    y = (1.0 - f) * (-band.bow_bottom * q) + f * (band.rise + band.bow_top * q)
    return np.column_stack([2.0 * across * half, y])


def _even_marks(
    surface: EnvelopeSurface,
    g_centre: float,
    count: int,
    rim_point: Callable[[FloatArray], FloatArray],
    rim_flat: Callable[[FloatArray], tuple[IntArray, FloatArray]],
    corners: FloatArray | None = None,
    samples: int = MARK_EASE_SAMPLES,
) -> tuple[FloatArray, FloatArray]:
    r"""Envelope-side match marks that spread the attachment ease evenly, and the ease.

    Both edges of the attachment seam are cut cloth: the skin rim on its pieces and the
    footprint line marked on the flat envelope panels. Flattening the envelope gores
    makes the marked line slightly longer or shorter than the footprint on the designed
    surface, which the rim matches, so the two sides differ by an *ease* that the
    builder works in between match marks; across a gore and along it the flat panel
    differs in opposite senses, so the difference changes sign round the rim.

    With :math:`R(\phi)` the rim length on the flat skin pieces and :math:`H(\phi)` the
    marked-line length on the flat panels from :math:`\phi = 0`, the rim marks stay at
    :math:`\phi_j = 2\pi j / n` and the envelope marks go to :math:`\psi_j` with

    .. math:: H(\psi_j) = R(\phi_j)\, \frac{H(2\pi)}{R(2\pi)},

    so every interval eases the same fraction of its length:

    .. math:: e_j = \bigl(R(\phi_{j+1}) - R(\phi_j)\bigr)\Bigl(1 - \frac{H(2\pi)}{R(2\pi)}\Bigr).

    Placing both marks at the same angle instead lets the ease of one interval reach many
    times the average. Lengths are summed over ``samples`` steps per interval plus the
    ``corners`` of a polyline rim (so a free-form rim's chords are followed exactly); a
    step that crosses from one piece or panel to the next uses its 3D length (both sides
    are sewn there, and the step is a few mm). :math:`\psi_j` is interpolated linearly
    within a step.

    Parameters
    ----------
    surface : EnvelopeSurface
        Envelope.
    g_centre : float
        Gore position of the base point, gore widths (fixes the panel numbering).
    count : int
        Number of match marks.
    rim_point : callable
        Angles (rad) to 3D rim points, m.
    rim_flat : callable
        Angles (rad) to (piece index, flat rim point in that piece, m).
    corners : ndarray, optional
        Angles of the rim's polyline vertices, rad (for a free-form rim).
    samples : int
        Uniform steps per mark interval.

    Returns
    -------
    psi : ndarray, shape (count,)
        Angles of the envelope-side marks, rad (``psi[0] = 0``).
    ease : ndarray, shape (count,)
        :math:`e_j`: rim length minus marked-line length between mark ``j`` and the
        next, m (positive: the rim is longer).
    """
    two_pi = 2.0 * math.pi
    phi_m = two_pi * np.arange(count) / count
    extra = np.zeros(0) if corners is None else np.mod(np.asarray(corners, float), two_pi)
    phi = np.unique(np.concatenate([np.linspace(0.0, two_pi, count * samples + 1), extra]))
    p3 = rim_point(phi)
    piece, rim_xy = rim_flat(phi)
    s, theta, _ = surface.locate(p3)
    n_g = surface.gore_count
    g = surface.gore_position(theta)
    g = g_centre + np.mod(g - g_centre + 0.5 * n_g, n_g) - 0.5 * n_g
    cell = np.floor(g).astype(np.int64)
    row = surface.row_index(s)
    host_xy = np.zeros((len(phi), 2))
    panel = cell * (len(surface.rows) + 1) + row
    for key in np.unique(panel):
        sel = panel == key
        c, r = int(cell[sel][0]), int(row[sel][0])
        host_xy[sel] = _panel_xy(surface, s[sel], g[sel], c, r)
    d3 = np.linalg.norm(np.diff(p3, axis=0), axis=1)

    def cumulative(group: IntArray, xy: FloatArray) -> FloatArray:
        d_flat = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        d = np.where(group[1:] == group[:-1], d_flat, d3)
        out: FloatArray = np.concatenate([[0.0], np.cumsum(d)])
        return out

    rim = cumulative(piece, rim_xy)
    line = cumulative(panel, host_xy)
    rim_marks = np.interp(phi_m, phi, rim)
    target = rim_marks * (line[-1] / rim[-1])
    psi: FloatArray = np.interp(target, line, phi)
    rim_next = np.append(rim_marks[1:], rim[-1])
    target_next = np.append(target[1:], line[-1])
    ease: FloatArray = (rim_next - rim_marks) - (target_next - target)
    return psi, ease


def _attachment(
    surface: EnvelopeSurface, s: FloatArray, theta: FloatArray, g_centre: float
) -> list[AttachmentLine]:
    n_g = surface.gore_count
    g = surface.gore_position(theta)
    g = g_centre + np.mod(g - g_centre + 0.5 * n_g, n_g) - 0.5 * n_g
    tops = [r.s_top for r in surface.rows[:-1]]
    pts = [(float(s[0]), float(g[0]))]
    closed_s, closed_g = np.append(s, s[0]), np.append(g, g[0])
    for i in range(len(s)):
        (s_a, g_a), (s_b, g_b) = (closed_s[i], closed_g[i]), (closed_s[i + 1], closed_g[i + 1])
        cuts: list[float] = []
        for k in range(math.floor(min(g_a, g_b)) + 1, math.ceil(max(g_a, g_b))):
            if g_a != g_b:
                cuts.append((k - g_a) / (g_b - g_a))
        for top in tops:
            if (s_a - top) * (s_b - top) < 0.0:
                cuts.append((top - s_a) / (s_b - s_a))
        for f in sorted(c for c in cuts if 0.0 < c < 1.0):
            pts.append((s_a + f * (s_b - s_a), g_a + f * (g_b - g_a)))
        pts.append((float(s_b), float(g_b)))
    arr = np.array(pts)
    mid_s = 0.5 * (arr[:-1, 0] + arr[1:, 0])
    mid_g = 0.5 * (arr[:-1, 1] + arr[1:, 1])
    keys = list(
        zip(np.floor(mid_g).astype(int).tolist(), surface.row_index(mid_s).tolist(), strict=True)
    )
    runs: list[tuple[tuple[int, int], list[int]]] = []
    for i, key in enumerate(keys):
        if runs and runs[-1][0] == key:
            runs[-1][1].append(i + 1)
        else:
            runs.append((key, [i, i + 1]))
    if len(runs) > 1 and runs[0][0] == runs[-1][0]:
        key, idx = runs.pop()
        runs[0] = (key, idx[:-1] + runs[0][1])
    out = []
    for (cell, row), idx in runs:
        sel = arr[idx]
        out.append(
            AttachmentLine(
                gore=cell % n_g + 1,
                row=surface.rows[row].label,
                points=_panel_xy(surface, sel[:, 0], sel[:, 1], cell, row),
            )
        )
    return out


def _host_location(
    surface: EnvelopeSurface, s: float, theta: float, g_centre: float
) -> tuple[int, str, tuple[float, float]]:
    n_g = surface.gore_count
    g = float(surface.gore_position(np.array([theta]))[0])
    g = g_centre + ((g - g_centre + 0.5 * n_g) % n_g) - 0.5 * n_g
    cell = math.floor(g)
    row = int(surface.row_index(np.array([s]))[0])
    xy = _panel_xy(surface, np.array([s]), np.array([g]), cell, row)[0]
    return cell % n_g + 1, surface.rows[row].label, (float(xy[0]), float(xy[1]))


def design_primitive(
    primitive: Primitive,
    surface: EnvelopeSurface,
    seam_allowance: float = 0.0125,
    feed_hole_radius: float | None = None,
    tolerance: float = DEFAULT_TOLERANCE,
    samples: int = 720,
    feed_holes: Sequence[tuple[float, float, float]] = (),
    seam_clearance: float = FEED_HOLE_SEAM_CLEARANCE,
    footprint_slant: float = FOOTPRINT_SLANT,
) -> PrimitiveDesign:
    """Place a primitive on the envelope and derive its attachment and cutting pattern.

    Parameters
    ----------
    primitive : Dome, Tube or Revolved
        Feature definition, m and deg.
    surface : EnvelopeSurface
        Host envelope (:meth:`EnvelopeSurface.from_design`).
    seam_allowance : float
        Seam allowance added round every skin piece, m.
    feed_hole_radius : float, optional
        Radius of a hole cut in the envelope under the feature to feed it, m.
    tolerance : float
        Length tolerance of the pattern checks, m.
    samples : int
        Footprint samples round the axis.
    feed_holes : sequence of (float, float, float)
        More holes cut in the envelope inside the footprint: tape position (m), azimuth
        (rad) and finished radius (m) of each.
    seam_clearance : float
        Least distance from a feed hole's finished edge to the finished seams of the
        envelope panel it is cut in, m (check *feed hole clear of seams*; see
        :func:`feed_hole_seam_clearance`).
    footprint_slant : float
        A revolved shape's gore whose footprint (or top) rises more than this across it
        is developed along true parallels and cut along it, m (:data:`FOOTPRINT_SLANT`;
        a scale model scales it, so its pieces are the full-size ones scaled).

    Returns
    -------
    PrimitiveDesign
        Footprint, attachment lines, match marks, cutting pattern and checks.

    Raises
    ------
    PrimitiveError
        When the primitive cannot be placed (outside the envelope, touching it again,
        base too large for the local curvature).
    """
    primitive.validate()
    inputs = DesignInputs(
        float(seam_allowance),
        None if feed_hole_radius is None else float(feed_hole_radius),
        float(tolerance),
        int(samples),
        tuple((float(a), float(b), float(c)) for a, b, c in feed_holes),
        float(seam_clearance),
        float(footprint_slant),
    )
    pl = primitive.placement
    if not 1 <= pl.gore <= surface.gore_count:
        raise PrimitiveError(f"{primitive.name}: gore must be within 1..{surface.gore_count}")
    length = surface.profile.meridian_length
    if not 0.0 < pl.tape_position < length:
        raise PrimitiveError(f"{primitive.name}: tape position must be within (0, {length:.3f}) m")
    s0, theta0 = pl.tape_position, surface.theta_at(pl.gore, pl.across)
    base, axis, b1, b2 = _axis_frame(surface, pl, s0, theta0)
    if isinstance(primitive, FreeformShape):
        placed = _design_freeform(
            primitive,
            surface,
            s0,
            theta0,
            base,
            axis,
            b1,
            b2,
            seam_allowance,
            feed_hole_radius,
            tolerance,
            feed_holes,
        )
        placed.checks += _seam_clearance_checks(placed, seam_clearance)
        placed.inputs = inputs
        return placed
    skin = _Skin(primitive, surface, base, axis, b1, b2, samples)
    fp = skin.at(np.zeros(samples), skin.phi)
    fp_s, fp_theta, _ = surface.locate(fp)
    g_centre = pl.gore - 0.5 + pl.across
    _check_splits(primitive, skin)

    pieces = _pieces(skin, primitive, footprint_slant)
    cut: list[CutPiece] = []
    for piece in pieces:
        finished, edges = _outline(piece)
        lower = edges.pop("rim")
        if piece.tier > 0:
            edges["bottom"] = lower
        cut.append(
            CutPiece(
                label=_piece_label(primitive, piece.index, piece.tier),
                finished=finished,
                cut=offset_polygon(finished, seam_allowance) if seam_allowance > 0 else finished,
                rim=lower if piece.tier == 0 else None,
                edges=edges,
                surface_area=_surface_area(piece.skin, piece),
                tier=piece.tier,
                index=piece.index,
            )
        )
    if shaped_crown(primitive):
        # The cap cut from the skin inside the crown outline, flattened (ADR-0054).
        cap = skin.crown_flat()
        disc = cap.flat[cap.top]
        seams = _seams(primitive)
        ends = skin.crown_flat_at(pieces[-1].skin.at(np.ones(len(seams) - 1), seams[:-1]))
        e3 = cap.x[cap.tri]
        area = 0.5 * float(
            np.linalg.norm(np.cross(e3[:, 1] - e3[:, 0], e3[:, 2] - e3[:, 0]), axis=1).sum()
        )
        cut.append(
            CutPiece(
                label=f"{primitive.name}-TIP",
                finished=disc,
                cut=offset_polygon(disc, seam_allowance) if seam_allowance > 0 else disc,
                rim=None,
                edges={"top": np.vstack([disc, disc[:1]])},
                surface_area=area,
                seam_points=tuple((float(x), float(y)) for x, y in ends),
                role="tip",
                tier=len(pieces) // primitive.pieces - 1,
            )
        )
    elif primitive.closed_tip and (twisted(primitive) or cap_moved(primitive)):
        # The cap's edge where the pieces end, laid flat in its plane (the cap is flat).
        seams = _seams(primitive)
        top = pieces[-1].skin
        ang = seams[0] + np.linspace(0.0, 2.0 * math.pi, 384, endpoint=False)
        disc = skin.cap_xy(top.at(np.ones(len(ang)), ang))
        ends = skin.cap_xy(top.at(np.ones(len(seams) - 1), seams[:-1]))
        cut.append(
            CutPiece(
                label=f"{primitive.name}-TIP",
                finished=disc,
                cut=offset_polygon(disc, seam_allowance) if seam_allowance > 0 else disc,
                rim=None,
                edges={"top": np.vstack([disc, disc[:1]])},
                surface_area=polygon_area(disc),
                seam_points=tuple((float(x), float(y)) for x, y in ends),
                role="tip",
                tier=len(pieces) // primitive.pieces - 1,
            )
        )
    elif primitive.closed_tip:
        ang = np.linspace(0.0, 2.0 * math.pi, 192, endpoint=False)
        disc = primitive.tip_radius * np.column_stack([np.cos(ang), np.sin(ang)])
        cut.append(
            CutPiece(
                label=f"{primitive.name}-TIP",
                finished=disc,
                cut=offset_polygon(disc, seam_allowance) if seam_allowance > 0 else disc,
                rim=None,
                edges={"top": np.vstack([disc, disc[:1]])},
                surface_area=math.pi * primitive.tip_radius**2,
                seam_points=tuple(
                    (primitive.tip_radius * math.cos(a), primitive.tip_radius * math.sin(a))
                    for a in _seams(primitive)[:-1]
                ),
                role="tip",
                tier=len(pieces) // primitive.pieces - 1,
            )
        )

    # The rim is the lower edge of the first tier's pieces.
    ring = [p for p in pieces if p.tier == 0]
    phi_0 = ring[0].phi_a
    bounds = np.array([p.phi_b for p in ring])

    def rim_flat(phi: FloatArray) -> tuple[IntArray, FloatArray]:
        pm = phi_0 + np.mod(phi - phi_0, 2.0 * math.pi)
        k = np.minimum(np.searchsorted(bounds, pm), len(ring) - 1)
        xy = np.zeros((len(pm), 2))
        for kk in np.unique(k):
            sel = k == kk
            xy[sel] = ring[int(kk)].flat(np.zeros(int(sel.sum())), pm[sel])
        return k, xy

    count = primitive.pieces * primitive.marks_per_piece
    psi, mark_ease = _even_marks(
        surface, g_centre, count, lambda phi: skin.at(np.zeros(len(phi)), phi), rim_flat
    )
    marks = []
    seams = _seams(primitive)
    for j in range(count):
        phi = 2.0 * math.pi * j / count
        k = _piece_at(primitive, seams, phi)
        if phi > ring[k].phi_b:  # the last piece reaches past the first seam + 2 pi
            phi -= 2.0 * math.pi
        elif phi < ring[k].phi_a:  # seams turned forward: the first piece starts after 0
            phi += 2.0 * math.pi
        point = skin.at(np.zeros(1), np.array([psi[j]]))
        s_m, th_m, _ = surface.locate(point)
        gore, row, host_xy = _host_location(surface, float(s_m[0]), float(th_m[0]), g_centre)
        pxy = ring[k].flat(np.zeros(1), np.array([phi]))[0]
        marks.append(
            MatchMark(
                number=j + 1,
                phi_deg=math.degrees(phi % (2.0 * math.pi)),
                gore=gore,
                row=row,
                host_xy=host_xy,
                piece=_piece_label(primitive, k),
                piece_xy=(float(pxy[0]), float(pxy[1])),
                host_phi_deg=math.degrees(float(psi[j])),
            )
        )

    feed = None
    if feed_hole_radius is not None:
        if feed_hole_radius <= 0.0:
            raise PrimitiveError(f"{primitive.name}: feed hole radius must be positive")
        gore, row, centre = _host_location(surface, s0, theta0, g_centre)
        feed = FeedHoleMark(gore, row, centre, feed_hole_radius)

    design = PrimitiveDesign(
        primitive=primitive,
        surface=surface,
        base_s=s0,
        base_theta=theta0,
        base_point=base,
        axis=axis,
        b1=b1,
        b2=b2,
        footprint_phi=skin.phi,
        footprint_points=fp,
        footprint_s=fp_s,
        footprint_theta=fp_theta,
        pieces=cut,
        attachment=_attachment(surface, fp_s, fp_theta, g_centre),
        marks=marks,
        feed_hole=feed,
        checks=[],
        _skin=skin,
    )
    design.mark_ease = mark_ease
    design.extra_feed_holes = _extra_feed_holes(design, feed_holes, g_centre)
    design.checks = _checks(design, pieces, tolerance)
    design.checks += _seam_clearance_checks(design, seam_clearance)
    design.inputs = inputs
    return design


#: Footprint samples of a drawing preview (:func:`preview_primitive`).
PREVIEW_SAMPLES = 96


def preview_primitive(
    primitive: Primitive, surface: EnvelopeSurface, samples: int = PREVIEW_SAMPLES
) -> PrimitiveDesign:
    """A placed primitive's 3D skin and footprint only, fast enough to draw on every edit.

    The skin is built exactly as :func:`design_primitive` builds it (same base frame,
    profile, seams, splits and cap), with ``samples`` footprint points instead of 720 (a
    free-form mesh is clipped and cut along its seams as for its placement, ADR-0089). The
    cut pieces are not flattened and nothing is checked, so the result is a drawing aid
    only (``preview`` is True; its pieces, attachment, marks and checks are empty): the
    design, its checks and the build pack always come from :func:`design_primitive`.

    Parameters
    ----------
    primitive : Dome, Tube, Revolved or FreeformShape
        Feature definition, m and deg.
    surface : EnvelopeSurface
        Host envelope.
    samples : int
        Footprint samples round the axis (a free-form shape's footprint keeps its own
        vertices).

    Returns
    -------
    PrimitiveDesign
        Base frame, footprint (m, rad) and skin; ``preview`` True.

    Raises
    ------
    PrimitiveError
        When the primitive cannot be placed.
    """
    primitive.validate()
    pl = primitive.placement
    if not 1 <= pl.gore <= surface.gore_count:
        raise PrimitiveError(f"{primitive.name}: gore must be within 1..{surface.gore_count}")
    length = surface.profile.meridian_length
    if not 0.0 < pl.tape_position < length:
        raise PrimitiveError(f"{primitive.name}: tape position must be within (0, {length:.3f}) m")
    s0, theta0 = pl.tape_position, surface.theta_at(pl.gore, pl.across)
    base, axis, b1, b2 = _axis_frame(surface, pl, s0, theta0)
    skin: Any
    if isinstance(primitive, FreeformShape):
        from envelopelab.features.freeform import build_mesh_skin

        try:
            skin = build_mesh_skin(primitive, surface, base, axis, b1, b2, flatten=False)
        except FeatureBuildError as exc:
            raise PrimitiveError(str(exc)) from exc
        fp_phi, fp = _mesh_footprint(skin)
    else:
        skin = _Skin(primitive, surface, base, axis, b1, b2, samples)
        fp_phi, fp = skin.phi, skin.at(np.zeros(samples), skin.phi)
        _check_splits(primitive, skin)
    fp_s, fp_theta, _ = surface.locate(fp)
    return PrimitiveDesign(
        primitive=primitive,
        surface=surface,
        base_s=s0,
        base_theta=theta0,
        base_point=base,
        axis=axis,
        b1=b1,
        b2=b2,
        footprint_phi=fp_phi,
        footprint_points=fp,
        footprint_s=fp_s,
        footprint_theta=fp_theta,
        pieces=[],
        attachment=[],
        marks=[],
        feed_hole=None,
        checks=[],
        _skin=skin,
        preview=True,
    )


def _piece_at(primitive: Primitive, seams: FloatArray, phi: float) -> int:
    """Index of the piece round the axis at angle ``phi`` (rad, in [0, 2 pi)); a point on
    a seam belongs to the piece after it."""
    m = primitive.pieces
    rel = phi - float(seams[0])
    if rel < 0.0:  # seams turned forward: the first piece starts after phi = 0
        rel += 2.0 * math.pi
    if primitive.panel_widths:
        k = int(np.searchsorted(seams - seams[0], rel, side="right")) - 1
    else:
        k = int(rel // (2.0 * math.pi / m))
    return min(max(k, 0), m - 1)


def _check_splits(primitive: RevolvedPrimitive, skin: _Skin) -> None:
    """Raise :class:`PrimitiveError` when a horizontal split is not above the footprint
    all round (it would cut the rim), reaches the top, or crosses another split."""
    if not primitive.splits:
        return
    gap = MIN_SPLIT_GAP * skin.total
    if all(split_line(primitive, i).kind == "circle" for i in range(len(primitive.splits))):
        heights = split_heights(primitive, skin.total)
        if float(heights[-1]) >= skin.top_min() - gap:
            raise PrimitiveError(
                f"{primitive.name}: the highest horizontal split reaches the moved cap; lower "
                "it or move the cap less"
            )
        lowest = float(heights[0])
        top = float(np.max(skin.u0))
        if lowest <= top + gap:
            need = (top / skin.total + MIN_SPLIT_GAP) if skin.total > 0 else 1.0
            raise PrimitiveError(
                f"{primitive.name}: the lowest horizontal split ({primitive.splits[0]:.0%} of "
                f"the profile) is not above the footprint all round; raise it above {need:.0%}"
            )
        return
    # Splits that follow the footprint or are set per seam (ADR-0070): checked all round.
    ph = np.linspace(0.0, 2.0 * math.pi, 721)
    rim = skin.u0_at(ph)
    top_u = skin.top_at(ph) if skin._top is not None else np.full(len(ph), skin.total)
    below = rim
    for i in range(len(primitive.splits)):
        edge = split_curve(primitive, skin, i)
        u = edge(ph) if callable(edge) else np.full(len(ph), float(edge))
        what = "the footprint" if i == 0 else f"split {i}"
        if float(np.min(u - below)) <= gap:
            raise PrimitiveError(
                f"{primitive.name}: horizontal split {i + 1} comes within "
                f"{MIN_SPLIT_GAP:.0%} of the profile of {what} somewhere round the shape; "
                "raise it there"
            )
        below = u
    if float(np.min(top_u - below)) <= gap:
        raise PrimitiveError(
            f"{primitive.name}: the highest horizontal split comes within "
            f"{MIN_SPLIT_GAP:.0%} of the profile of the top somewhere round the shape; lower "
            "it there"
        )


def _extra_feed_holes(
    design: PrimitiveDesign, holes: Sequence[tuple[float, float, float]], g_centre: float
) -> tuple[FeedHoleMark, ...]:
    """Feed holes at envelope points (tape position m, azimuth rad, radius m)."""
    out = []
    for s, theta, radius in holes:
        if radius <= 0.0:
            raise PrimitiveError(f"{design.primitive.name}: feed hole radius must be positive")
        gore, row, centre = _host_location(design.surface, float(s), float(theta), g_centre)
        chart = _chart(design, np.array([float(s)]), np.array([float(theta)]))[0]
        out.append(
            FeedHoleMark(gore, row, centre, float(radius), (float(chart[0]), float(chart[1])))
        )
    return tuple(out)


def _checks(design: PrimitiveDesign, pieces: list[_Piece], tol: float) -> list[DesignCheck]:
    p, surface = design.primitive, design.surface
    out: list[DesignCheck] = []

    def check(
        name: str, value: float, limit: float, unit: str, bad: CheckSeverity, msg: str
    ) -> None:
        out.append(DesignCheck(name, value, limit, unit, "info" if value <= limit else bad, msg))

    length = surface.profile.meridian_length
    s_lo, s_hi = float(design.footprint_s.min()), float(design.footprint_s.max())
    clearance = min(s_lo, length - s_hi)
    out.append(
        DesignCheck(
            "footprint between mouth and crown",
            clearance,
            0.0,
            "m",
            "info" if clearance > 0.0 else "error",
            f"footprint spans tape positions {s_lo:.3f}-{s_hi:.3f} m of {length:.3f} m",
        )
    )
    rim = sum(_length(c.rim) for c in design.pieces if c.rim is not None)
    check(
        "rim length",
        abs(rim - design.footprint_length),
        tol,
        "m",
        "error",
        f"skin rim {rim:.4f} m against footprint {design.footprint_length:.4f} m",
    )
    if len(design.mark_ease):
        line = sum(a.length for a in design.attachment)
        worst = float(np.abs(design.mark_ease).max())
        check(
            "attachment ease",
            worst,
            tol,
            "m",
            "error",
            "largest difference between the skin rim and the line marked on the flat "
            f"envelope panels between two match marks ({worst * 1000:.1f} mm; in total rim "
            f"{rim:.4f} m against marked line {line:.4f} m, {(rim - line) * 1000:+.1f} mm "
            f"eased over {len(design.mark_ease)} mark intervals; more match marks per piece "
            "spread it further)",
        )
    m = p.pieces
    tiers = max(len(pieces) // m, 1)
    worst_pair, worst_flat = 0.0, 0.0
    t = np.linspace(0.0, 1.0, 241)
    for i in range(tiers):
        for j in range(m if m > 1 else 0):
            ja, jb = i * m + j, i * m + (j + 1) % m
            a, b = design.pieces[ja], design.pieces[jb]
            worst_pair = max(worst_pair, abs(_length(a.edges["right"]) - _length(b.edges["left"])))
            phi = pieces[ja].phi_b
            seam3d = (
                # This tier's part of the seam on the mesh (the right side of the panel).
                float(pieces[ja].arc(pieces[ja].right, True)[-1])  # type: ignore[attr-defined]
                if isinstance(p, FreeformShape)
                else _length(pieces[ja].skin.at(t, np.full(len(t), phi)))
            )
            worst_flat = max(
                worst_flat,
                abs(_length(a.edges["right"]) / seam3d - 1.0),
                abs(_length(b.edges["left"]) / seam3d - 1.0),
            )
        if m == 1:  # a single tube panel is sewn to itself along one seam
            c = design.pieces[i]
            worst_pair = max(worst_pair, abs(_length(c.edges["right"]) - _length(c.edges["left"])))
    if p.closed_tip and (
        isinstance(p, FreeformShape) or twisted(p) or cap_moved(p) or shaped_crown(p)
    ):
        # The panel tops are sewn round the cap's edge.
        skin_pieces = [c for c in design.pieces if c.role != "tip"]
        tops = sum(_length(c.edges["top"]) for c in skin_pieces[-m:])
        edge = _length(next(c for c in design.pieces if c.role == "tip").edges["top"])
        check(
            "cap seam match",
            abs(tops - edge),
            tol,
            "m",
            "error",
            f"panel tops {tops:.4f} m against the cap's edge {edge:.4f} m",
        )
    check(
        "skin seam match",
        worst_pair,
        tol,
        "m",
        "error",
        "largest length difference between the two sides of a skin seam",
    )
    if tiers > 1:
        worst_split = max(
            abs(
                _length(design.pieces[i * m + k].edges["top"])
                - _length(design.pieces[(i + 1) * m + k].edges["bottom"])
            )
            for i in range(tiers - 1)
            for k in range(m)
        )
        check(
            "split seam match",
            worst_split,
            tol,
            "m",
            "error",
            "largest length difference between a piece's top and the bottom of the piece "
            "above it (horizontal splits)",
        )
    check(
        "seam flattening",
        worst_flat,
        SEAM_FLATTENING_LIMIT,
        "-",
        "warning",
        "largest relative difference between a flat seam edge and the designed 3D seam "
        + (
            "(flattening a doubly curved piece changes its seams, so the sewn dome is "
            "fuller than designed; more gores reduce it, the simulation predicts it)"
            if not _developable(p)
            else "(frustum panels are exact developments)"
        ),
    )
    distortion = max(
        abs(c.flat_area / c.surface_area - 1.0) for c in design.pieces if c.surface_area > 0
    )
    check(
        "area distortion",
        distortion,
        AREA_DISTORTION_LIMIT,
        "-",
        "warning",
        "largest relative difference between a piece's flat and designed area",
    )
    crossed = sorted({a.gore for a in design.attachment})
    rows = sorted({a.row for a in design.attachment})
    out.append(
        DesignCheck(
            "host panels",
            float(len(design.attachment)),
            0.0,
            "-",
            "info",
            f"footprint crosses gores {crossed} and rows {rows}; mark it on every listed "
            "panel before assembly",
        )
    )
    if design.feed_hole is not None:
        hole = design.feed_hole
        e_hoop, e_up, _ = surface.frame(design.base_s, design.base_theta)
        rel = design.footprint_points - design.base_point
        loop = np.column_stack([rel @ e_hoop, rel @ e_up])
        ang = np.linspace(0.0, 2.0 * math.pi, 64, endpoint=False)
        ring = hole.radius * np.column_stack([np.cos(ang), np.sin(ang)])
        inside = bool(points_in_polygon(ring, loop).all())
        out.append(
            DesignCheck(
                "feed hole inside footprint",
                0.0 if inside else 1.0,
                0.0,
                "-",
                "info" if inside else "error",
                f"feed hole of radius {hole.radius:.3f} m at the base point",
            )
        )
    if design.extra_feed_holes:
        loop = _chart(design, design.footprint_s, design.footprint_theta)
        ang = np.linspace(0.0, 2.0 * math.pi, 64, endpoint=False)
        for hole in design.extra_feed_holes:
            ring = np.asarray(hole.chart_xy) + hole.radius * np.column_stack(
                [np.cos(ang), np.sin(ang)]
            )
            inside = bool(points_in_polygon(ring, loop).all())
            out.append(
                DesignCheck(
                    "feed hole inside footprint",
                    0.0 if inside else 1.0,
                    0.0,
                    "-",
                    "info" if inside else "error",
                    f"feed hole of radius {hole.radius:.3f} m in gore {hole.gore} row {hole.row}",
                )
            )
    return out


# --------------------------------------------------------------------------------------
# Analysis model
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EnvelopeHost(HostSurface):
    r"""The true envelope round a primitive, in the host chart and frame of the builder.

    The chart is :math:`u = r(s)\,\Delta\theta` (true hoop arc), :math:`v = s - s_0`
    (true meridian arc); the frame puts the base point at :math:`(0, 0, z_0)` with the
    hoop direction along :math:`+y` (:class:`~envelopelab.features.builder.HostSurface`).
    The inherited radii are the local values at the base point and only set the
    far-field prestress of the patch (:func:`~envelopelab.features.builder.shell_prestress`).
    """

    design: PrimitiveDesign | None = field(default=None, compare=False, repr=False)

    def _d(self) -> PrimitiveDesign:
        assert self.design is not None
        return self.design

    def _rotation(self) -> FloatArray:
        c, si = math.cos(-self._d().base_theta), math.sin(-self._d().base_theta)
        return np.array([[c, -si, 0.0], [si, c, 0.0], [0.0, 0.0, 1.0]])

    def hoop_radius_at(self, v: float) -> float:
        """Distance of the parallel at chart height ``v`` (m) from the axis, m."""
        d = self._d()
        return float(d.surface.radius_height(np.array([d.base_s + v]))[0][0])

    def map(self, uv: FloatArray) -> FloatArray:
        """3D positions of chart points (m), shape (n, 3)."""
        uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
        return _to_host_frame(self._d(), _from_chart(self._d(), uv))

    def _theta_s(self, uv: FloatArray) -> tuple[FloatArray, FloatArray]:
        d = self._d()
        uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
        s = d.base_s + uv[:, 1]
        r, _ = d.surface.radius_height(s)
        return d.base_theta + uv[:, 0] / r, s

    def normal(self, uv: FloatArray) -> FloatArray:
        """Outward unit normals at chart points, shape (n, 3)."""
        d = self._d()
        theta, s = self._theta_s(uv)
        dr = np.interp(s, d.surface.profile.s, d.surface._dr)
        dz = np.interp(s, d.surface.profile.s, d.surface._dz)
        n = np.column_stack([dz * np.cos(theta), dz * np.sin(theta), -dr])
        out: FloatArray = (n / np.linalg.norm(n, axis=1)[:, None]) @ self._rotation().T
        return out

    def tangent_u(self, uv: FloatArray) -> FloatArray:
        """Unit hoop tangents at chart points, shape (n, 3)."""
        theta, _ = self._theta_s(uv)
        t = np.column_stack([-np.sin(theta), np.cos(theta), np.zeros(len(theta))])
        out: FloatArray = t @ self._rotation().T
        return out

    def height_above(self, points: FloatArray) -> FloatArray:
        """Signed distance of 3D points (host frame) from the envelope, m."""
        d = self._d()
        p = np.asarray(points, dtype=np.float64).reshape(-1, 3).copy()
        r0, _ = d.surface.radius_height(np.array([d.base_s]))
        p[:, 0] += float(r0[0])
        return d.surface.signed_distance(p @ self._rotation())


#: Below this turn of the meridian per unit length, 1/m, the envelope round a shape is
#: taken as straight (a cone, :math:`R_1 = \infty`; source: assumed, rounding level).
STRAIGHT_CURVATURE = 1e-9


def host_surface_at(design: PrimitiveDesign, window: float = 0.25) -> EnvelopeHost:
    r"""Host of a primitive's sub-model: the true envelope round the base point.

    The local radii (for the far-field prestress only) are :math:`R_1`, the meridian
    radius of curvature from the tangent-angle change over ``base_s +- window``, and
    :math:`R_2 = r/\cos\beta`. Where the meridian is straight there (a turn below
    :data:`STRAIGHT_CURVATURE` per m, e.g. between the control points of a profile of
    straight segments) the envelope is locally a cone and :math:`R_1 = \infty`: the
    prestress is then the exact membrane state of a pressurised cone,
    :math:`N_\theta = p R_2`, :math:`N_m = p R_2 / 2`
    (:func:`~envelopelab.features.builder.shell_prestress`).

    Parameters
    ----------
    design : PrimitiveDesign
        Placed primitive.
    window : float
        Half the tape length over which :math:`R_1` is measured, m.

    Returns
    -------
    EnvelopeHost
        Host with its chart origin at the base point.

    Raises
    ------
    PrimitiveError
        Where the envelope curves inward (toward its axis) round the base point: the
        membrane would not be taut there in this model.
    """
    surface, s0 = design.surface, design.base_s
    prof = surface.profile
    lo, hi = max(0.0, s0 - window), min(prof.meridian_length, s0 + window)
    dr = np.interp([lo, s0, hi], prof.s, surface._dr)
    dz = np.interp([lo, s0, hi], prof.s, surface._dz)
    ang = np.unwrap(np.arctan2(dz, dr))
    curvature = float(ang[2] - ang[0]) / max(hi - lo, 1e-12)
    if curvature < -STRAIGHT_CURVATURE:
        raise PrimitiveError(
            f"{design.primitive.name}: the envelope curves inward under the shape "
            f"({s0:.2f} m up the tape); a shape needs a part of the envelope that is "
            "curved outward or straight"
        )
    beta = math.atan2(-float(dr[1]), float(dz[1]))
    r0, z0 = surface.radius_height(np.array([s0]))
    return EnvelopeHost(
        # A straight stretch (a cone) has an infinite meridian radius.
        meridian_radius=math.inf if curvature <= STRAIGHT_CURVATURE else 1.0 / curvature,
        hoop_radius=float(r0[0]) / math.cos(beta),
        normal_elevation=beta,
        centre_height=float(z0[0]),
        source="design envelope (surface of revolution of the load-tape meridian)",
        design=design,
    )


def _chart(design: PrimitiveDesign, s: FloatArray, theta: FloatArray) -> FloatArray:
    r"""Host-chart coordinates of envelope points (tape position m, azimuth rad), m.

    :math:`v = s - s_0` is the true meridian arc and :math:`u = r(s)\,\Delta\theta` the
    true hoop arc, so lengths on the envelope carry over to the host patch.
    """
    v = np.asarray(s, float) - design.base_s
    dth = np.mod(np.asarray(theta, float) - design.base_theta + math.pi, 2.0 * math.pi) - math.pi
    r, _ = design.surface.radius_height(np.asarray(s, float))
    return np.column_stack([r * dth, v])


def _from_chart(design: PrimitiveDesign, chart: FloatArray) -> FloatArray:
    """Envelope points (m) of host-chart coordinates (inverse of :func:`_chart`)."""
    s = design.base_s + chart[:, 1]
    r, _ = design.surface.radius_height(s)
    return design.surface.point(s, design.base_theta + chart[:, 0] / r)


def _to_host_frame(design: PrimitiveDesign, points: FloatArray) -> FloatArray:
    c, si = math.cos(-design.base_theta), math.sin(-design.base_theta)
    rot = np.array([[c, -si, 0.0], [si, c, 0.0], [0.0, 0.0, 1.0]])
    out: FloatArray = points @ rot.T
    r0, _ = design.surface.radius_height(np.array([design.base_s]))
    out[:, 0] -= float(r0[0])
    return out


def _chord_rest(skin: _Band, rest: FloatArray, par: FloatArray, samples: int = 9) -> FloatArray:
    r"""Rest triangles of flat facets standing in for curved cloth.

    A triangle's sides are chords of the designed surface while the cut cloth between
    its corners follows the surface, so each flat side length is scaled by
    chord / arc of the same path on the designed surface. That keeps the pattern's
    own strain (flat against designed) and removes the faceting excess
    :math:`pprox (\kappa h)^2/24` that would otherwise read as slack cloth; the factor
    tends to 1 as the mesh is refined.

    Parameters
    ----------
    skin : _Band
        Tier of the designed skin the triangles lie on.
    rest : ndarray, shape (m, 3, 2)
        Flat corner coordinates, m.
    par : ndarray, shape (m, 3, 2)
        Corner parameters :math:`(t, \phi)`.
    samples : int
        Points along each side for its arc length.

    Returns
    -------
    ndarray, shape (m, 3, 2)
        Corrected rest triangles, m (corner 0 and the direction of side 01 kept).
    """
    f = np.linspace(0.0, 1.0, samples)
    lengths = np.empty((len(rest), 3))
    for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0))):
        pa, pb = par[:, a], par[:, b]
        path = pa[:, None, :] + f[None, :, None] * (pb - pa)[:, None, :]
        pts = skin.at(path[..., 0].ravel(), path[..., 1].ravel()).reshape(len(rest), samples, 3)
        arc = np.linalg.norm(np.diff(pts, axis=1), axis=2).sum(axis=1)
        chord = np.linalg.norm(pts[:, -1] - pts[:, 0], axis=1)
        flat = np.linalg.norm(rest[:, b] - rest[:, a], axis=1)
        lengths[:, k] = flat * np.divide(chord, arc, out=np.ones_like(arc), where=arc > 1e-12)
    l01, l12, l20 = lengths.T
    out = rest.copy()
    e = rest[:, 1] - rest[:, 0]
    e /= np.linalg.norm(e, axis=1)[:, None]
    n = np.column_stack([-e[:, 1], e[:, 0]])
    x2 = (l01**2 + l20**2 - l12**2) / (2.0 * l01)
    y2 = np.sqrt(np.clip(l20**2 - x2**2, 0.0, None))
    ok = (l01 + l12 > l20) & (l12 + l20 > l01) & (l20 + l01 > l12)
    out[ok, 1] = rest[ok, 0] + l01[ok, None] * e[ok]
    out[ok, 2] = rest[ok, 0] + x2[ok, None] * e[ok] + y2[ok, None] * n[ok]
    return out


@dataclass
class _SkinFactory:
    r"""Meshes the as-cut pieces round the conformed footprint loop (see the builder).

    Every piece is triangulated in its own flat pattern coordinates, so the triangles'
    rest shapes are the cut cloth. Seam, rim, split, tip and apex nodes are shared
    between the pieces that meet there; interior nodes are placed on the designed shape
    through the inverse of the piece's development. Every node keeps its meridian
    path position and angle :math:`(u, \phi)`, so a node on a horizontal split is the
    same for the tier below (its top, :math:`t = 1`) and the tier above (its bottom,
    :math:`t = 0`).
    """

    design: PrimitiveDesign
    host: HostSurface

    @staticmethod
    def _seam_ts(band: _Band, phi: float, size: float) -> FloatArray:
        dense = np.linspace(0.0, 1.0, 401)
        pts = band.at(dense, np.full(len(dense), phi))
        arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        count = max(2, int(math.ceil(arc[-1] / size)))
        out: FloatArray = np.interp(np.linspace(0.0, arc[-1], count + 1), arc, dense)
        return out

    def __call__(self, rim_chart: FloatArray, size: float) -> DesignedSkin:
        design, skin = self.design, self.design._skin
        prim = design.primitive
        assert not isinstance(prim, FreeformShape)  # a mesh skin has its own factory
        inputs = design.inputs
        pieces = _pieces(skin, prim, FOOTPRINT_SLANT if inputs is None else inputs.footprint_slant)
        bands = sorted({id(p.skin): p.skin for p in pieces}.values(), key=lambda b: b.tier)
        m = prim.pieces
        tiers = len(bands)
        seams = _seams(prim)
        # Where each piece starts and ends round the axis from the first seam, rad (equal
        # pieces keep the arithmetic of a whole number of widths).
        if prim.panel_widths:
            start, end = seams[:-1] - seams[0], seams[1:] - seams[0]
        else:
            width = 2.0 * math.pi / m
            start, end = width * np.arange(m), width * np.arange(1, m + 1)
        widths = end - start
        notes: list[str] = []
        rel = _from_chart(design, rim_chart) - design.base_point
        radial = rel - np.outer(rel @ design.axis, design.axis)
        phi_rel = np.mod(np.arctan2(rel @ design.b2, rel @ design.b1) - seams[0], 2.0 * math.pi)
        # The footprint node on every skin seam (the nearest one where conforming the
        # footprint to a host tape crossing moved it).
        seam_node: list[int] = []
        for j in range(m):
            gap = np.abs(np.mod(phi_rel - start[j] + math.pi, 2.0 * math.pi) - math.pi)
            k = int(np.argmin(gap))
            off = float(gap[k] * np.linalg.norm(radial[k]))
            if off > 1e-6:
                notes.append(
                    f"skin seam {j + 1} meets the footprint {off * 1000:.0f} mm from its "
                    "design position (a host tape crosses nearby)"
                )
            seam_node.append(k)
        if len(set(seam_node)) != m:
            raise FeatureBuildError(f"{prim.name}: skin seams too close for the mesh size")
        for j, k in enumerate(seam_node):
            phi_rel[k] = start[j]
        seam_set = set(seam_node)

        def ring(radius: float) -> tuple[list[int], FloatArray]:
            """Nodes per piece on a circle of ``radius`` (m), and their angles (rad)."""
            if not prim.panel_widths:
                n = max(1, int(math.ceil(radius * width / size)))
                return [n] * m, seams[0] + width * np.arange(m * n) / n
            per = [max(1, int(math.ceil(radius * float(w) / size))) for w in widths]
            phi = np.concatenate(
                [seams[k] + widths[k] * np.arange(per[k]) / per[k] for k in range(m)]
            )
            return per, phi

        def first(per: list[int], k: int) -> int:
            return int(sum(per[:k]))

        closed = prim.closed_tip
        tip_per: list[int] = []
        tip_phi: FloatArray = np.zeros(0)
        if closed:
            tip_per, tip_phi = ring(prim.tip_radius)
        splits = []  # per split: (nodes per piece, angles, path position u)
        for band in bands[1:]:
            # Nodes spaced for the split's mean radius (a split need not be a circle).
            u_mean = float(np.mean(band.u0_at(np.linspace(0.0, 2.0 * math.pi, 73))))
            rho, _ = skin._rz(np.array([u_mean]))
            splits.append((*ring(float(rho[0])), u_mean))

        keys: dict[tuple[Any, ...], int] = {}
        positions: list[FloatArray] = []
        tris: list[IntArray] = []
        rests: list[FloatArray] = []
        grains: list[FloatArray] = []
        seam_edges: dict[str, IntArray] = {}
        # (u, phi) of every node, and the tier and t of the piece that made it (a piece
        # of the same tier reads that t as it is; another tier converts u).
        params: list[tuple[float, float, int, float]] = []

        def node(key: tuple[Any, ...], band: _Band, t: float, phi: float) -> int:
            if key not in keys:
                keys[key] = len(positions)
                positions.append(band.at(np.array([t]), np.array([phi]))[0])
                u = float(band.u_of(np.array([t]), np.array([phi]))[0])
                params.append((u, phi, band.tier, t))
            return keys[key]

        # Samples along every seam of every tier, shared by the pieces either side of it.
        seam_t = [[self._seam_ts(band, float(seams[j]), size) for j in range(m)] for band in bands]
        chains: dict[int, list[IntArray]] = {}
        for piece in pieces:
            band, k, i = piece.skin, piece.index, piece.tier
            j_b = (k + 1) % m
            lower: list[_Entry]
            if i == 0:
                inner = sorted(
                    (
                        q
                        for q in range(len(rim_chart))
                        if q not in seam_set and start[k] <= phi_rel[q] < end[k]
                    ),
                    key=lambda q: float(phi_rel[q]),
                )
                lower = [(("rim", seam_node[k]), 0.0, piece.phi_a)]
                lower += [(("rim", q), 0.0, float(seams[0] + phi_rel[q])) for q in inner]
                lower.append((("rim", seam_node[j_b]), 0.0, piece.phi_b))
            else:
                per, phi_s, _u = splits[i - 1]
                n_s = len(phi_s)
                lower = [
                    (("split", i - 1, first(per, k) + q), 0.0, float(phi_s[first(per, k) + q]))
                    for q in range(per[k])
                ]
                lower.append((("split", i - 1, first(per, j_b) % n_s), 0.0, piece.phi_b))
            right: list[_Entry] = [
                (("seam", i, j_b, q), float(t), piece.phi_b)
                for q, t in enumerate(seam_t[i][j_b][1:-1], 1)
            ]
            top: list[_Entry]
            if i < tiers - 1:
                per, phi_s, _u = splits[i]
                n_s = len(phi_s)
                top = [(("split", i, first(per, j_b) % n_s), 1.0, piece.phi_b)]
                top += [
                    (("split", i, first(per, k) + q), 1.0, float(phi_s[first(per, k) + q]))
                    for q in reversed(range(per[k]))
                ]
            elif closed:
                n_t = len(tip_phi)
                top = [(("tip", first(tip_per, j_b) % n_t), 1.0, piece.phi_b)]
                top += [
                    (("tip", first(tip_per, k) + q), 1.0, float(tip_phi[first(tip_per, k) + q]))
                    for q in reversed(range(tip_per[k]))
                ]
            else:
                top = [(("apex",), 1.0, piece.phi_c)]
            left: list[_Entry] = [
                (("seam", i, k, q), float(t), piece.phi_a)
                for q, t in reversed(list(enumerate(seam_t[i][k][1:-1], 1)))
            ]
            boundary = lower + right + top + left
            flat_b = np.array(
                [piece.flat(np.array([t]), np.array([ph]))[0] for _, t, ph in boundary]
            )
            xy, tri = _mesh_disc(flat_b, size)
            dist, hit = cKDTree(xy).query(flat_b)
            scale = max(1.0, float(np.ptp(flat_b)))
            if np.any(dist > 1e-6 * scale) or len(set(hit.tolist())) != len(hit):
                raise FeatureBuildError(
                    f"{prim.name}: piece {_piece_label(prim, k, i)} boundary was not kept"
                )
            local = np.full(len(xy), -1, dtype=np.int64)
            for (key, t, ph), h in zip(boundary, hit, strict=True):
                local[h] = node(key, band, t, ph)
            free = np.flatnonzero(local < 0)
            if len(free):
                t_f, ph_f = piece.inverse(xy[free])
                local[free] = len(positions) + np.arange(len(free))
                positions.extend(band.at(t_f, ph_f))
                u_f = band.u_of(t_f, ph_f)
                params.extend(
                    (float(u), float(ph), i, float(t))
                    for u, ph, t in zip(u_f.tolist(), ph_f.tolist(), t_f.tolist(), strict=True)
                )
            # Node parameters as this piece sees them (the apex angle is the piece's).
            par = np.array(
                [
                    (t, ph)
                    if tier == i
                    else (float(band.t_of(np.array([u]), np.array([ph]))[0]), ph)
                    for u, ph, tier, t in (params[g] for g in local)
                ]
            )
            for (key, _, ph), h in zip(boundary, hit, strict=True):
                if key[0] == "apex":
                    par[h] = (1.0, ph)
            tris.append(local[tri])
            rests.append(_chord_rest(band, xy[tri], par[tri]))
            grains.append(np.tile([0.0, 1.0], (len(tri), 1)))
            chain = [keys[e[0]] for e in [lower[-1], *right, top[0]]]
            if m > 1 or k == 0:
                chains.setdefault(j_b, []).append(np.column_stack([chain[:-1], chain[1:]]))
        for j_b, parts in chains.items():
            seam_edges[f"{prim.name}:seam {j_b + 1}"] = np.vstack(parts)
        for i, (_per, phi_s, _u) in enumerate(splits):
            ids = np.array([keys[("split", i, q)] for q in range(len(phi_s))], dtype=np.int64)
            seam_edges[f"{prim.name}:split {i + 1}"] = np.column_stack([ids, np.roll(ids, -1)])
        shaped = shaped_crown(prim)
        if closed and shaped:
            # The shaped cap as cut and flattened (ADR-0054): its edge nodes are the top
            # nodes of the pieces; inside, every node starts on the skin where it was cut.
            cap = skin.crown_flat()
            edge = bands[-1].at(np.ones(len(tip_phi)), tip_phi)
            disc = skin.crown_flat_at(edge)
            xy, tri = _mesh_disc(disc, size)
            _, hit = cKDTree(xy).query(disc)
            local = np.full(len(xy), -1, dtype=np.int64)
            for q, h in enumerate(hit):
                local[h] = node(("tip", q), bands[-1], 1.0, float(tip_phi[q]))
            free = np.flatnonzero(local < 0)
            local[free] = len(positions) + np.arange(len(free))
            if len(free):
                positions.extend(cap.to_world(xy[free]))
            tris.append(local[tri])
            rests.append(xy[tri])
            grains.append(np.tile([1.0, 0.0], (len(tri), 1)))
            ids = local[hit]
            seam_edges[f"{prim.name}:tip seam"] = np.column_stack([ids, np.roll(ids, -1)])
        elif closed:
            crown = twisted(prim) or cap_moved(prim)
            if crown:
                # The cap's edge where the pieces end, in the cap's flat plane.
                disc = skin.cap_xy(bands[-1].at(np.ones(len(tip_phi)), tip_phi))
            else:
                disc = prim.tip_radius * np.column_stack([np.cos(tip_phi), np.sin(tip_phi)])
            xy, tri = _mesh_disc(disc, size)
            _, hit = cKDTree(xy).query(disc)
            local = np.full(len(xy), -1, dtype=np.int64)
            for q, h in enumerate(hit):
                local[h] = node(("tip", q), bands[-1], 1.0, float(tip_phi[q]))
            free = np.flatnonzero(local < 0)
            local[free] = len(positions) + np.arange(len(free))
            if crown:
                origin, e1, e2, normal = skin.cap_frame()
                rise = (
                    skin.cap_rise(xy[free])
                    if cap_moved(prim)
                    else _cap_rise(prim, np.hypot(xy[free, 0], xy[free, 1]))
                )
                positions.extend(
                    origin
                    + np.outer(xy[free, 0], e1)
                    + np.outer(xy[free, 1], e2)
                    + np.outer(rise, normal)
                )
            else:
                centre = design.base_point + prim.tip_height * design.axis
                positions.extend(
                    centre
                    + np.outer(xy[free, 0], design.b1)
                    + np.outer(xy[free, 1], design.b2)
                    + np.outer(_cap_rise(prim, np.hypot(xy[free, 0], xy[free, 1])), design.axis)
                )
            tris.append(local[tri])
            rests.append(xy[tri])
            grains.append(np.tile([1.0, 0.0], (len(tri), 1)))
            ids = local[hit]
            seam_edges[f"{prim.name}:tip seam"] = np.column_stack([ids, np.roll(ids, -1)])
        rim_index = np.array([keys[("rim", q)] for q in range(len(rim_chart))], dtype=np.int64)
        return DesignedSkin(
            positions=_to_host_frame(design, np.array(positions)),
            triangles=np.concatenate(tris),
            rest_uv=np.concatenate(rests),
            grain=np.concatenate(grains),
            rim_index=rim_index,
            seams=seam_edges,
            notes=notes,
        )


def _cap_rise(prim: Primitive, rho: FloatArray) -> FloatArray:
    """Height of the designed surface above a cap's plane at radii ``rho`` (m) inside it.

    A cap closes a shape that comes to a point; its nodes start on that pointed surface
    (curved and taut), not on the flat cap, so the solve starts near the inflated shape. A
    tip disc of the shape itself (a tube's or a profile's last radius) starts flat (0).
    """
    import dataclasses

    if not isinstance(prim, Dome | Revolved) or prim.cap_radius <= 0.0:
        return np.zeros(len(rho))
    if isinstance(prim, Revolved) and not prim._capped:
        return np.zeros(len(rho))
    r_full, z_full = dataclasses.replace(prim, cap_radius=0.0).meridian(4001)
    inner = r_full <= prim.cap_radius
    order = np.argsort(r_full[inner])
    rise = np.interp(rho, r_full[inner][order], z_full[inner][order]) - prim.tip_height
    out: FloatArray = np.maximum(rise, 0.0)
    return out


def primitive_appendage(
    design: PrimitiveDesign,
    mesh_size: float = 0.15,
    margin: float | None = None,
    load_tape: TapeMaterial | None = None,
    row_tape: TapeMaterial | None = None,
    rim_tape: TapeMaterial | None = None,
    hem_tape: TapeMaterial | None = None,
    pressure: PressureSpec | None = None,
    host_zone: str = "host",
    skin_zone: str = "skin",
) -> AppendageSpec:
    """Sub-model specification of a placed primitive with its as-cut skin.

    The skin rests in the flat shapes of its cut pieces (:class:`CutPiece`, finished
    lines), sewn along their seams and to the envelope along the footprint; the host is
    a patch of the envelope round the footprint with its load tapes (gore seams) and,
    optionally, horizontal row tapes. Build it with
    :func:`~envelopelab.features.builder.build_appendage` and solve it like any other
    appendage.

    Parameters
    ----------
    design : PrimitiveDesign
        Placed primitive (:func:`design_primitive`).
    mesh_size : float
        Target element size, m.
    margin : float, optional
        Host patch margin round the footprint, m (default half the footprint's larger
        side).
    load_tape, row_tape, rim_tape, hem_tape : TapeMaterial, optional
        Vertical load tapes, horizontal row tapes, the tape round the footprint and the
        feed-hole hem; ``None`` leaves that tape out.
    pressure : PressureSpec, optional
        Chamber pressure; default ``fed`` (loss factor 0.1, assumed) through the design's
        feed hole.
    host_zone, skin_zone : str
        Material zones of the envelope patch and the skin.

    Returns
    -------
    AppendageSpec
        Specification with ``skin_mode="designed"``.
    """
    prim = design.primitive
    skin = design._skin
    # Footprint nodes: every skin seam plus an even subdivision of each piece's rim.
    seams = _seams(prim)
    phis: list[float] = []
    for a, b in zip(seams[:-1], seams[1:], strict=True):
        arc = _length(skin.rim_points(np.linspace(a, b, 65)))
        count = max(2, int(math.ceil(arc / mesh_size)))
        phis += list(np.linspace(a, b, count, endpoint=False))
    phi = np.array(phis)
    s, theta, _ = design.surface.locate(skin.rim_points(phi))
    host = host_surface_at(design)
    chart = _chart(design, s, theta)
    on_seam = np.isin(phi, seams[:-1])
    # The designed footprint, densely, so host-mesh nodes between these lie on it too.
    dense = np.concatenate(
        [
            np.linspace(a, b, FOOTPRINT_CURVE_SAMPLES, endpoint=False)
            for a, b in zip(seams[:-1], seams[1:], strict=True)
        ]
    )
    s_c, theta_c, _ = design.surface.locate(skin.rim_points(dense))
    curve = _chart(design, s_c, theta_c)
    lo, hi = chart.min(axis=0), chart.max(axis=0)
    margin = margin if margin is not None else 0.5 * float((hi - lo).max())
    rect = (lo[0] - margin, lo[1] - margin, hi[0] + margin, hi[1] + margin)
    tapes: list[HostTape] = []
    if load_tape is not None:
        # Load tape k runs along the seam between gores k and k + 1 (seam 0: N and 1).
        v = np.linspace(rect[1], rect[3], 41)
        surface = design.surface
        for k in range(surface.gore_count):
            th = k * surface.gore_angle
            dth = (th - design.base_theta + math.pi) % (2.0 * math.pi) - math.pi
            if abs(dth) > 0.5 * math.pi:
                continue
            line = _chart(design, design.base_s + v, np.full(len(v), th))
            inside = (line[:, 0] > rect[0]) & (line[:, 0] < rect[2])
            if inside.sum() >= 2:
                tapes.append(HostTape(f"load tape {k}", line[inside], load_tape))
    if row_tape is not None:
        for band in design.surface.rows[:-1]:
            v_k = band.s_top - design.base_s
            if rect[1] < v_k < rect[3]:
                u = np.linspace(rect[0], rect[2], 41)
                tapes.append(
                    HostTape(
                        f"row seam {band.label}", np.column_stack([u, np.full(41, v_k)]), row_tape
                    )
                )
    holes = []
    if design.feed_hole is not None:
        holes.append(ChartHole("feed", (0.0, 0.0), design.feed_hole.radius, hem_tape))
    for i, extra in enumerate(design.extra_feed_holes):
        holes.append(ChartHole(f"feed {i + 2}", extra.chart_xy, extra.radius, hem_tape))
    if pressure is None:
        if not holes:
            raise PrimitiveError(
                f"{prim.name}: a fed feature needs a feed hole (feed_hole_radius) or an "
                "explicit pressure specification"
            )
        pressure = PressureSpec("fed", 0.1)
    return AppendageSpec(
        name=prim.name,
        footprint=chart,
        footprint_curve=curve,
        footprint_fixed=chart[on_seam],
        skin_mode="designed",
        skin_mesh=skin.factory(design, host),
        match_points=prim.pieces * prim.marks_per_piece,
        match_start=(0.0, 1.0),
        host=host,
        margin=margin,
        mesh_size=mesh_size,
        host_zone=host_zone,
        skin_zone=skin_zone,
        rim_tape=RimTapeSpec(rim_tape) if rim_tape is not None else None,
        host_tapes=tapes,
        holes=holes,
        pressure=pressure,
        intended={"projected_height_m": design.designed_height},
    )


def _mesh_footprint(skin: Any) -> tuple[FloatArray, FloatArray]:
    """A free-form skin's footprint in increasing angle round the axis: rad, m."""
    phi = np.mod(skin.rim_phi, 2.0 * math.pi)
    order = np.argsort(phi)
    return phi[order], skin.x[skin.rim_loop][order]


def _design_freeform(
    shape: FreeformShape,
    surface: EnvelopeSurface,
    s0: float,
    theta0: float,
    base: FloatArray,
    axis: FloatArray,
    b1: FloatArray,
    b2: FloatArray,
    seam_allowance: float,
    feed_hole_radius: float | None,
    tolerance: float,
    feed_holes: Sequence[tuple[float, float, float]] = (),
) -> PrimitiveDesign:
    """:func:`design_primitive` for a free-form mesh shape."""
    from envelopelab.features.freeform import (
        EDGE_STRAIN_LIMIT,
        build_mesh_skin,
        cap_outline,
        cut_outline,
        panel_outline,
    )

    try:
        skin = build_mesh_skin(shape, surface, base, axis, b1, b2)
    except FeatureBuildError as exc:
        raise PrimitiveError(str(exc)) from exc
    fp_phi, fp = _mesh_footprint(skin)
    fp_s, fp_theta, _ = surface.locate(fp)
    g_centre = shape.placement.gore - 0.5 + shape.placement.across
    pieces: list[CutPiece] = []
    strain = 0.0
    flat_pieces = [*skin.panels, *([skin.cap] if skin.cap is not None else [])]
    for k, panel in enumerate(flat_pieces):
        cap = k == len(skin.panels)
        finished, edges = cap_outline(panel) if cap else panel_outline(panel)
        if not cap and panel.tier > 0:
            # Above the rim tier the bottom is a split, sewn to the top of the piece below.
            edges["bottom"] = edges.pop("rim")
        e3 = panel.x[panel.tri]
        ef = panel.flat[panel.tri]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            l3 = np.linalg.norm(e3[:, a] - e3[:, b], axis=1)
            lf = np.linalg.norm(ef[:, a] - ef[:, b], axis=1)
            strain = max(strain, float(np.abs(lf / l3 - 1.0).max()))
        area = 0.5 * float(
            np.linalg.norm(np.cross(e3[:, 1] - e3[:, 0], e3[:, 2] - e3[:, 0]), axis=1).sum()
        )
        pieces.append(
            CutPiece(
                label=f"{shape.name}-TIP" if cap else _piece_label(shape, panel.index, panel.tier),
                finished=finished,
                cut=cut_outline(finished, seam_allowance),
                rim=edges.pop("rim", None),
                edges=edges,
                surface_area=area,
                seam_points=skin.cap_seam_points() if cap else (),
                role="tip" if cap else "panel",
                tier=0 if cap else panel.tier,
                index=0 if cap else panel.index,
            )
        )

    def rim_flat(phi: FloatArray) -> tuple[IntArray, FloatArray]:
        k = np.array([skin.panel_of(float(p)) for p in phi], dtype=np.int64)
        xy = np.zeros((len(phi), 2))
        for kk in np.unique(k):
            sel = k == kk
            xy[sel] = skin.rim_flat(int(kk), phi[sel])
        return k, xy

    count = shape.pieces * shape.marks_per_piece
    psi, mark_ease = _even_marks(
        surface, g_centre, count, skin.rim_points, rim_flat, corners=skin.rim_phi
    )
    marks = []
    for j in range(count):
        phi = 2.0 * math.pi * j / count
        point = skin.rim_points(np.array([psi[j]]))
        s_m, th_m, _ = surface.locate(point)
        gore, row, host_xy = _host_location(surface, float(s_m[0]), float(th_m[0]), g_centre)
        k = skin.panel_of(phi)
        pxy = skin.rim_flat(k, np.array([phi]))[0]
        marks.append(
            MatchMark(
                number=j + 1,
                phi_deg=math.degrees(phi),
                gore=gore,
                row=row,
                host_xy=host_xy,
                piece=_piece_label(shape, k),
                piece_xy=(float(pxy[0]), float(pxy[1])),
                host_phi_deg=math.degrees(float(psi[j])),
            )
        )
    feed = None
    if feed_hole_radius is not None:
        if feed_hole_radius <= 0.0:
            raise PrimitiveError(f"{shape.name}: feed hole radius must be positive")
        gore, row, centre = _host_location(surface, s0, theta0, g_centre)
        feed = FeedHoleMark(gore, row, centre, feed_hole_radius)
    design = PrimitiveDesign(
        primitive=shape,
        surface=surface,
        base_s=s0,
        base_theta=theta0,
        base_point=base,
        axis=axis,
        b1=b1,
        b2=b2,
        footprint_phi=fp_phi,
        footprint_points=fp,
        footprint_s=fp_s,
        footprint_theta=fp_theta,
        pieces=pieces,
        attachment=_attachment(surface, fp_s, fp_theta, g_centre),
        marks=marks,
        feed_hole=feed,
        checks=[],
        _skin=skin,
    )

    design.mark_ease = mark_ease
    design.extra_feed_holes = _extra_feed_holes(design, feed_holes, g_centre)
    checks = _checks(design, skin.panels, tolerance)  # type: ignore[arg-type]
    checks.append(
        DesignCheck(
            "edge strain",
            strain,
            EDGE_STRAIN_LIMIT,
            "-",
            "info" if strain <= EDGE_STRAIN_LIMIT else "warning",
            "largest relative difference between a flat triangle side and the same side "
            "on the mesh (use more panels to reduce it)",
        )
    )
    design.checks = checks
    return design
