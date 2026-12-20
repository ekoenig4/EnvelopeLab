"""Generate the generic pattern-import fixtures (DXF files) in tests/fixtures/.

Run from the repository root:

    python tests/fixtures/generate_generic_fixtures.py

The DXF files are committed; this script documents exactly how they were made. Both
fixtures are synthetic designs built with :mod:`envelopelab.geometry.gore`, drawn in mm
with $INSUNITS = 4:

* ``standard_gore/panels.dxf``: 8 gores x 4 rows, CUT and SEW outlines, one label per
  row piece (``PANEL <row> x8``).
* ``special_shape/patterns.dxf``: 6 gores x 3 rows; row B carries a FEATURE circle (the
  finished rim of a hole for a tube appendage), a TAPE line and a GRAIN arrow; plus a
  tube (developed cone frustum) whose base arc is 40 mm longer than the hole rim
  (designed ease) and a cap disc that closes the tube.
* ``standard_gore/design.elproj``: the same 8-gore design as an EnvelopeLab project (design
  document with the control points below, rows fitted to its meridian, 25 mm allowance,
  100 degC internal at ISA sea level), used by the GUI workflow tests.
* ``full_size_gore/design.elproj``: a full-size envelope as an EnvelopeLab project: the
  ``smalley_90k`` natural shape (20 gores, cut between its mouth and vent stations) held at
  2600 m^3 envelope volume, 12 equal rows, 100 degC internal at ISA sea level, 400 kg
  payload. Test data only: nothing here says the design is airworthy.
* ``spherical_envelope/gores.dxf``: 12 gores x 5 rows of a sphere of radius 7 m between
  latitudes -72 deg (mouth) and +78 deg (crown ring), CUT and SEW outlines. Used for the
  preview-solver smoke solve and mesh-refinement study.

Pass fixture names (``standard_gore``, ``standard_gore_project``, ``full_size_gore``,
``special_shape``, ``spherical_envelope``) to
regenerate only those; the default regenerates all.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import numpy as np
from ezdxf.document import Drawing
from ezdxf.filemanagement import new as new_dxf

from envelopelab.geometry.gore import (
    GoreWidthModel,
    MeridianProfile,
    PanelRow,
    SeamAllowance,
    split_rows,
)
from envelopelab.geometry.polygon import FloatArray, offset_polygon

HERE = Path(__file__).resolve().parent
MM = 1000.0
ALLOWANCE = 0.025  # m


def _new_doc() -> Drawing:
    doc = new_dxf("R2010", setup=False)
    doc.header["$INSUNITS"] = 4
    doc.header["$TDCREATE"] = 2460000.0
    doc.header["$TDUPDATE"] = 2460000.0
    for name in ("CUT", "SEW", "FEATURE", "TAPE", "GRAIN", "NOTES"):
        doc.layers.add(name)
    return doc


def _poly(msp: object, points: FloatArray, layer: str, offset: tuple[float, float]) -> None:
    pts = [(float(x * MM + offset[0]), float(y * MM + offset[1])) for x, y in points]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})  # type: ignore[attr-defined]


def _text(msp: object, text: str, at: tuple[float, float], height: float = 60.0) -> None:
    msp.add_text(text, height=height, dxfattribs={"layer": "NOTES", "insert": at})  # type: ignore[attr-defined]


def _rows(n_gores: int, r: list[float], z: list[float], labels: list[str]) -> list[PanelRow]:
    """Equal-height rows covering the whole meridian (heights rounded to 0.1 mm)."""
    profile = MeridianProfile.from_control_points(r, z, samples=161)
    width = GoreWidthModel(n_gores=n_gores, form="small_bulge")
    height = math.floor(profile.meridian_length / len(labels) * 1e4) / 1e4
    heights = [height] * (len(labels) - 1)
    heights.append(profile.meridian_length - sum(heights))
    return split_rows(
        profile,
        width,
        heights,
        labels=labels,
        allowance=SeamAllowance(side=ALLOWANCE, bottom=ALLOWANCE, top=ALLOWANCE),
        corner="miter",
    )


def standard_gore() -> None:
    rows = _rows(8, STANDARD_GORE_R, STANDARD_GORE_Z, list("ABCD"))
    doc = _new_doc()
    msp = doc.modelspace()
    x = 0.0
    for row in rows:
        width = float(row.cut_outline[:, 0].max() - row.cut_outline[:, 0].min()) * MM
        x += width / 2 + 200.0
        _poly(msp, row.cut_outline, "CUT", (x, 0.0))
        _poly(msp, row.finished_outline, "SEW", (x, 0.0))
        _text(msp, f"PANEL {row.label} x8", (x - 150.0, row.finished_height * MM / 2))
        x += width / 2
    _text(msp, "GENERIC STANDARD GORE FIXTURE 1:1 mm", (0.0, -600.0), 120.0)
    doc.saveas(HERE / "standard_gore" / "panels.dxf")


STANDARD_GORE_R = [1.0, 2.6, 3.0, 2.2, 0.8]
STANDARD_GORE_Z = [0.0, 2.0, 4.5, 7.0, 8.2]


def standard_gore_project() -> None:
    from envelopelab.project.gore_design import equal_row_heights, profile_from_arrays
    from envelopelab.project.model import DesignState, Project, save_project
    from envelopelab.project.templates import new_design

    r, z = np.array(STANDARD_GORE_R), np.array(STANDARD_GORE_Z)
    length = profile_from_arrays(r, z).meridian_length
    design = new_design(
        name="generic standard gore fixture",
        points=list(zip(STANDARD_GORE_R, STANDARD_GORE_Z, strict=True)),
        gore_count=8,
        row_heights=equal_row_heights(length, 4),
        mouth_diameter=2.0 * STANDARD_GORE_R[0],
        top_diameter=2.0 * STANDARD_GORE_R[-1],
        seam_allowance=ALLOWANCE,
    )
    # Fixed metadata so that regenerating the fixture gives an identical file.
    design.meta.version_id = "v1-fixture"
    design.meta.created = design.meta.modified = datetime(2026, 9, 1, tzinfo=UTC)
    project = Project(state=DesignState(design=design.with_updated_hash()))
    save_project(project, HERE / "standard_gore" / "design.elproj")


FULL_SIZE_VOLUME = 2600.0  # m^3, envelope volume from the mouth to the top opening


def full_size_gore() -> None:
    from envelopelab.io.shape_file import load_shape_file
    from envelopelab.project.model import DesignState, Project, save_project

    shape = load_shape_file(HERE / "smalley_90k" / "shape.yaml")
    hold = {k: v for k, v in shape.hold.items() if k != "nominal_volume"}
    hold["envelope_volume"] = FULL_SIZE_VOLUME
    solution = shape.solve(hold)
    design = shape.design(
        solution,
        name="generic full-size gore fixture (2600 m^3)",
        row_count=12,
        payload_mass=400.0,
    )
    # Fixed metadata so that regenerating the fixture gives an identical file.
    design.meta.version_id = "v1-fixture"
    design.meta.created = design.meta.modified = datetime(2026, 10, 23, tzinfo=UTC)
    project = Project(state=DesignState(design=design.with_updated_hash()))
    save_project(project, HERE / "full_size_gore" / "design.elproj")


def _circle(radius: float, n: int = 128) -> FloatArray:
    a = np.linspace(0.0, 2 * math.pi, n, endpoint=False)
    return np.column_stack([radius * np.cos(a), radius * np.sin(a)])


def special_shape() -> None:
    rows = _rows(6, [0.9, 2.2, 2.4, 1.6, 0.7], [0.0, 1.8, 3.8, 5.8, 6.8], list("ABC"))
    doc = _new_doc()
    msp = doc.modelspace()
    x = 0.0
    for row in rows:
        width = float(row.cut_outline[:, 0].max() - row.cut_outline[:, 0].min()) * MM
        x += width / 2 + 200.0
        _poly(msp, row.cut_outline, "CUT", (x, 0.0))
        _poly(msp, row.finished_outline, "SEW", (x, 0.0))
        _text(msp, f"PANEL {row.label} x6", (x - 150.0, 300.0))
        if row.label == "B":
            centre = (x, row.finished_height * MM / 2 + 150.0)
            msp.add_circle(centre, 300.0, dxfattribs={"layer": "FEATURE"})
            msp.add_circle(centre, 275.0, dxfattribs={"layer": "FEATURE"})
            y_tape = 250.0
            half = float(np.interp(y_tape / MM, row.right_edge[:, 1], row.right_edge[:, 0]))
            msp.add_lwpolyline(
                [(x - 0.8 * half * MM, y_tape), (x + 0.8 * half * MM, y_tape)],
                dxfattribs={"layer": "TAPE"},
            )
            msp.add_line((x - 400.0, 150.0), (x + 400.0, 150.0), dxfattribs={"layer": "GRAIN"})
        x += width / 2
    # Tube: developed cone frustum, base radius r_b (hole rim 0.300 m + 40 mm ease), top
    # radius 0.150 m (cap), slant length 1.000 m.
    ease = 0.040
    r_b = 0.300 + ease / (2 * math.pi)
    r_t = 0.150
    slant = 1.0
    rho_b = r_b * slant / (r_b - r_t)
    rho_t = rho_b - slant
    phi = 2 * math.pi * r_b / rho_b
    a = np.linspace(-phi / 2, phi / 2, 65)
    apex = np.array([0.0, rho_b])

    def arc(rho: float, angles: FloatArray) -> FloatArray:
        return cast(FloatArray, apex + rho * np.column_stack([np.sin(angles), -np.cos(angles)]))

    tube = np.vstack([arc(rho_b, a), arc(rho_t, a[::-1])])
    tube_offset = (x + 2000.0, 0.0)
    _poly(msp, offset_polygon(tube, ALLOWANCE), "CUT", tube_offset)
    _poly(msp, tube, "SEW", tube_offset)
    _text(msp, "TUBE x1", (tube_offset[0] - 150.0, 500.0))
    cap = _circle(r_t)
    cap_offset = (x + 4000.0, 400.0)
    _poly(msp, offset_polygon(cap, ALLOWANCE), "CUT", cap_offset)
    _poly(msp, cap, "SEW", cap_offset)
    _text(msp, "CAP x1", (cap_offset[0] - 80.0, cap_offset[1]), 40.0)
    doc.saveas(HERE / "special_shape" / "patterns.dxf")


def spherical_envelope() -> None:
    radius = 7.0
    lat = np.radians(np.linspace(-72.0, 78.0, 1501))
    profile = MeridianProfile.from_points(radius * np.cos(lat), radius * np.sin(lat))
    labels = list("ABCDE")
    height = math.floor(profile.meridian_length / len(labels) * 1e4) / 1e4
    heights = [height] * (len(labels) - 1)
    heights.append(profile.meridian_length - sum(heights))
    rows = split_rows(
        profile,
        GoreWidthModel(n_gores=12, form="small_bulge"),
        heights,
        labels=labels,
        allowance=SeamAllowance(side=ALLOWANCE, bottom=ALLOWANCE, top=ALLOWANCE),
        corner="miter",
    )
    doc = _new_doc()
    msp = doc.modelspace()
    x = 0.0
    for row in rows:
        width = float(row.cut_outline[:, 0].max() - row.cut_outline[:, 0].min()) * MM
        x += width / 2 + 200.0
        _poly(msp, row.cut_outline, "CUT", (x, 0.0))
        _poly(msp, row.finished_outline, "SEW", (x, 0.0))
        _text(msp, f"PANEL {row.label} x12", (x - 150.0, row.finished_height * MM / 2))
        x += width / 2
    _text(msp, "GENERIC SPHERICAL ENVELOPE FIXTURE R 7 m 1:1 mm", (0.0, -600.0), 120.0)
    doc.saveas(HERE / "spherical_envelope" / "gores.dxf")


FIXTURES = {
    "standard_gore": standard_gore,
    "standard_gore_project": standard_gore_project,
    "full_size_gore": full_size_gore,
    "special_shape": special_shape,
    "spherical_envelope": spherical_envelope,
}

if __name__ == "__main__":
    import sys

    for name in sys.argv[1:] or list(FIXTURES):
        (HERE / name).mkdir(exist_ok=True)
        FIXTURES[name]()
