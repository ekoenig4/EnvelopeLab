"""The lines horizontal splits follow (ADR-0070): a circle, the footprint, or a height
set at every seam, for revolved and mesh shapes."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from envelopelab.atmosphere import celsius_to_kelvin
from envelopelab.export.sewing import sewing_plan, verify_sewing
from envelopelab.features.builder import build_appendage
from envelopelab.features.primitives import (
    Dome,
    EnvelopeSurface,
    FreeformShape,
    Placement,
    PrimitiveDesign,
    PrimitiveError,
    SplitKind,
    SplitLine,
    design_primitive,
    primitive_appendage,
    split_curve,
)
from envelopelab.features.scene import designed_display
from envelopelab.io.reference_mesh import ReferenceMesh
from envelopelab.project import edits
from envelopelab.project.gore_design import standard_gore_design
from envelopelab.project.model import dump_project, load_project_text
from envelopelab.project.session import ProjectSession
from envelopelab.project.shape_groups import mirrored
from envelopelab.project.shapes import (
    DomeShape,
    SplitLineSpec,
    moved_split_values,
    resample_seams,
    split_piece,
    split_values,
    to_primitive,
)
from envelopelab.solvers.model import OperatingConditions
from envelopelab.validation.preview_solver import GENERIC_FABRIC, GENERIC_TAPE
from envelopelab.validation.primitives import SPHERE_RADIUS, ellipsoid_mesh, sphere_envelope

DESIGN = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)
SURFACE = EnvelopeSurface.from_design(DESIGN)
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "standard_gore" / "design.elproj"
CUSTOM = (0.3, 0.4, 0.5, 0.6, 0.5, 0.4)


def _dome(lines: tuple[SplitLine, ...], lean: float = 20.0, splits: float = 0.45) -> Dome:
    return Dome(
        "ear",
        Placement(3, 12.0, lean_deg=lean),
        1.0,
        1.2,
        gores=6,
        splits=(splits,),
        split_lines=lines,
    )


def _seam_rise(d: PrimitiveDesign) -> float:
    """How far the top of the rim tier rises between its two seams, m (0: level)."""
    p = d.pieces[0]
    return float(abs(p.edges["right"][-1][1] - p.edges["left"][0][1]))


def test_a_circle_line_is_the_split_as_before() -> None:
    plain = design_primitive(_dome(()), SURFACE)
    circle = design_primitive(_dome((SplitLine("circle"),)), SURFACE)
    for a, b in zip(plain.pieces, circle.pieces, strict=True):
        np.testing.assert_array_equal(a.finished, b.finished)


@pytest.mark.parametrize("kind", ["footprint", "custom"])
def test_a_split_line_lies_at_its_share_of_every_seam(kind: SplitKind) -> None:
    lines = (SplitLine(kind, CUSTOM if kind == "custom" else ()),)
    prim = _dome(lines)
    d = design_primitive(prim, SURFACE)
    skin = d._skin
    curve = split_curve(prim, skin, 0)
    assert callable(curve)
    from envelopelab.features.primitives import seam_angles

    seams = seam_angles(prim)[:-1]
    u0 = skin.u0_at(seams)
    want = np.asarray(CUSTOM) if kind == "custom" else np.full(6, 0.45)
    np.testing.assert_allclose((curve(seams) - u0) / (skin.total - u0), want, atol=1e-9)
    # A leaning dome's footprint is not level: a split that follows it is not either.
    checks = {c.name: c for c in d.checks}
    assert checks["split seam match"].passed and checks["skin seam match"].passed
    check = verify_sewing(sewing_plan(d))
    assert check.passed, check.problems
    assert sum(p.surface_area for p in d.pieces) == pytest.approx(
        sum(p.surface_area for p in design_primitive(_dome(()), SURFACE).pieces), rel=1e-3
    )


def test_a_split_that_follows_a_leaning_footprint_fits_where_a_circle_cannot() -> None:
    """At 20 deg the footprint climbs to more than 10 % of the profile on the high side:
    a circle there would cut the rim; following the footprint it stays 10 % above it, a
    thin tier between two slanted edges."""
    with pytest.raises(PrimitiveError, match="not above the footprint"):
        design_primitive(_dome((), lean=20.0, splits=0.1), SURFACE)
    d = design_primitive(_dome((SplitLine("footprint"),), lean=20.0, splits=0.1), SURFACE)
    assert {c.name: c for c in d.checks}["split seam match"].passed
    assert verify_sewing(sewing_plan(d)).passed
    shown = designed_display(d)
    assert shown.tier is not None and set(shown.tier.tolist()) == {0, 1}


def test_custom_heights_that_cross_or_leave_the_skin_are_refused() -> None:
    crossing = Dome(
        "ear",
        Placement(3, 12.0),
        1.0,
        1.2,
        gores=6,
        splits=(0.4, 0.6),
        split_lines=(SplitLine("custom", (0.3, 0.7, 0.3, 0.3, 0.3, 0.3)), SplitLine()),
    )
    with pytest.raises(PrimitiveError, match="split 2 comes within"):
        design_primitive(crossing, SURFACE)
    with pytest.raises(PrimitiveError, match="needs a height at each of the 6 seams"):
        design_primitive(_dome((SplitLine("custom", (0.4, 0.5)),)), SURFACE)


def test_a_split_line_sews_into_one_skin_in_the_simulation() -> None:
    d = design_primitive(_dome((SplitLine("custom", CUSTOM),)), SURFACE, feed_hole_radius=0.2)
    hot = OperatingConditions.hot_air(celsius_to_kelvin(100.0), mouth_height=0.0)
    spec = primitive_appendage(d, 0.15, load_tape=GENERIC_TAPE, rim_tape=GENERIC_TAPE)
    am = build_appendage(spec, hot, {"host": GENERIC_FABRIC, "skin": GENERIC_FABRIC})
    skin = am.model.triangles[am.skin_triangles]
    edges = np.sort(np.concatenate([skin[:, [0, 1]], skin[:, [1, 2]], skin[:, [2, 0]]]), axis=1)
    uniq, count = np.unique(edges, axis=0, return_counts=True)
    assert np.isin(uniq[count == 1], am.rim_nodes).all()
    assert "ear:split 1" in {s.name for s in am.model.seams}


# -- mesh shapes ------------------------------------------------------------------------

SPHERE = sphere_envelope()
EQUATOR = 0.5 * math.pi * SPHERE_RADIUS - SPHERE.profile.s[0] - 0.15 * math.pi * SPHERE_RADIUS
MESH = ellipsoid_mesh(0.8, 0.8, 0.7, -0.1)
REF = ReferenceMesh(np.asarray(MESH.vertices), np.asarray(MESH.triangles), "test ellipsoid")


def _mesh(lean: float, lines: tuple[SplitLine, ...], split: float = 0.3) -> FreeformShape:
    return FreeformShape(
        "m",
        Placement(2, EQUATOR, lean_deg=lean),
        REF,
        8,
        2,
        0.15,
        splits=(split,),
        split_lines=lines,
    )


def test_a_mesh_split_that_follows_the_footprint_fits_a_leaning_shape() -> None:
    with pytest.raises(PrimitiveError, match="between .*% and .*% of the shape's height"):
        design_primitive(_mesh(35.0, ()), SPHERE)
    d = design_primitive(_mesh(35.0, (SplitLine("footprint"),)), SPHERE)
    assert {c.name: c for c in d.checks}["split seam match"].passed
    assert verify_sewing(sewing_plan(d)).passed
    skin = d._skin
    # The split runs 30 % of the way from the rim to the top at every angle.
    split = np.vstack([p.x[p.rim] for p in skin.panels[8:16]])
    assert np.abs(skin.split_fields[0](split)).max() < 1e-6
    shown = designed_display(d)
    assert shown.tier is not None and set(shown.tier.tolist()) == {0, 1}


def test_a_custom_mesh_split_sews() -> None:
    heights = (0.3, 0.4, 0.5, 0.6, 0.7, 0.6, 0.5, 0.4)
    d = design_primitive(_mesh(0.0, (SplitLine("custom", heights),), 0.5), SPHERE)
    assert verify_sewing(sewing_plan(d)).passed
    assert len(d.pieces) == 17  # 8 + 8 panels and the cap


# -- project data -----------------------------------------------------------------------


def _spec(**kw: object) -> DomeShape:
    data = {
        "kind": "dome",
        "name": "ear",
        "placement": {"gore": 3, "tape_position": 12.0, "lean_deg": 20.0},
        "base_radius": 1.0,
        "height": 1.2,
        "gores": 6,
        "splits": [0.45],
    }
    data.update(kw)
    return DomeShape.model_validate(data)


def test_split_lines_are_stored_only_when_set_and_reach_the_primitive() -> None:
    assert "split_lines" not in _spec().model_dump(mode="json")
    spec = _spec(split_lines=[{"kind": "custom", "seams": list(CUSTOM)}])
    assert spec.model_dump(mode="json")["split_lines"][0]["seams"] == list(CUSTOM)
    prim = to_primitive(spec)
    assert prim.split_lines == (SplitLine("custom", CUSTOM),)
    with pytest.raises(ValueError, match="1 lines for 2 splits"):
        _spec(splits=[0.3, 0.6], split_lines=[{"kind": "footprint"}])
    with pytest.raises(ValueError, match="2 seam heights for 6 seams"):
        _spec(split_lines=[{"kind": "custom", "seams": [0.4, 0.5]}])
    with pytest.raises(ValueError, match="only a custom split line"):
        SplitLineSpec(kind="footprint", seams=[0.5])


def test_lines_are_saved_in_format_13_and_format_12_files_read_with_circles() -> None:
    session = ProjectSession.open(FIXTURE)
    spec = _spec(placement={"gore": 4, "tape_position": 6.8, "lean_deg": 20.0})
    edits.add_shape(session, spec)
    data = json.loads(dump_project(session.project))
    assert data["format_version"] == 13
    assert "split_lines" not in data["state"]["shapes"][0]
    edits.update_shape(session, "ear", {"split_lines": [{"kind": "footprint", "seams": []}]})
    data = json.loads(dump_project(session.project))
    assert data["state"]["shapes"][0]["split_lines"] == [{"kind": "footprint", "seams": []}]
    back = load_project_text(json.dumps(data))
    assert back.state.shapes[0].split_lines[0].kind == "footprint"
    del data["state"]["shapes"][0]["split_lines"]
    data["format_version"] = 12
    old = load_project_text(json.dumps(data))
    assert old.format_version == 13 and not old.state.shapes[0].split_lines


def test_editing_helpers_keep_lines_with_their_splits() -> None:
    values = split_values(
        [0.7, 0.2, 0.4],
        [{"kind": "footprint"}, {"kind": "circle"}, {"kind": "custom", "seams": [0.3, 0.5]}],
    )
    assert values["splits"] == [0.2, 0.4, 0.7]  # the custom split at its seams' mean
    assert [line["kind"] for line in values["split_lines"]] == ["circle", "custom", "footprint"]
    assert split_values([0.5], [{"kind": "circle"}])["split_lines"] == []
    assert resample_seams([0.3, 0.5], 4) == [0.3, 0.4, 0.5, 0.4]
    spec = _spec(split_lines=[{"kind": "custom", "seams": list(CUSTOM)}])
    moved = moved_split_values(spec, 0, [0.55])
    assert moved["split_lines"][0]["seams"] == pytest.approx([f + 0.1 for f in CUSTOM])
    halves = split_piece(spec, 2)
    assert halves["split_lines"][0]["seams"] == [0.3, 0.4, 0.5, 0.55, 0.6, 0.5, 0.4]


def test_a_mirror_twin_has_the_custom_heights_mirrored() -> None:
    spec = _spec(
        placement={"gore": 3, "tape_position": 12.0},
        split_lines=[{"kind": "custom", "seams": list(CUSTOM)}],
    )
    data = mirrored(spec, 3.5, 12)
    assert data["split_lines"][0]["seams"] == [0.4, 0.3, 0.4, 0.5, 0.6, 0.5]
    a = design_primitive(to_primitive(spec), SURFACE)
    b = design_primitive(to_primitive(DomeShape.model_validate(data)), SURFACE)
    # The twin's pieces are the originals turned over: piece k is the mirror of -k.
    for k in range(6):
        pa, pb = a.pieces[k], b.pieces[(-k) % 6]
        assert pb.flat_area == pytest.approx(pa.flat_area, rel=1e-4)
