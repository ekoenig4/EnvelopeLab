"""Horizontal splits of mesh-form special shapes (ADR-0069): every panel cut across by
planes square to the shape's axis, as the revolved shapes' splits."""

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
    FreeformShape,
    Placement,
    PrimitiveDesign,
    PrimitiveError,
    design_primitive,
    primitive_appendage,
)
from envelopelab.features.scene import designed_display
from envelopelab.io.reference_mesh import ReferenceMesh
from envelopelab.solvers.model import OperatingConditions
from envelopelab.validation.preview_solver import GENERIC_FABRIC, GENERIC_TAPE
from envelopelab.validation.primitives import SPHERE_RADIUS, ellipsoid_mesh, sphere_envelope

SPHERE = sphere_envelope()
EQUATOR = 0.5 * math.pi * SPHERE_RADIUS - SPHERE.profile.s[0] - 0.15 * math.pi * SPHERE_RADIUS
HOT = OperatingConditions.hot_air(
    celsius_to_kelvin(100.0), mouth_height=float(SPHERE.profile.z[0]), self_weight=False
)
MESH = ellipsoid_mesh(0.8, 0.8, 0.7, -0.1)
REF = ReferenceMesh(np.asarray(MESH.vertices), np.asarray(MESH.triangles), "test ellipsoid")


def _design(splits: tuple[float, ...], cap: float = 0.0, panels: int = 8) -> PrimitiveDesign:
    shape = FreeformShape("m", Placement(2, EQUATOR), REF, panels, 2, cap, splits=splits)
    return design_primitive(shape, SPHERE, feed_hole_radius=0.2)


def _length(points: np.ndarray) -> float:
    return float(np.linalg.norm(np.diff(np.asarray(points), axis=0), axis=1).sum())


def test_a_split_mesh_shape_has_a_tier_of_pieces_above_the_rim_tier() -> None:
    whole = _design(())
    split = _design((0.5,))
    labels = [p.label for p in split.pieces]
    assert labels[:2] == ["m-P1A", "m-P2A"] and labels[8:10] == ["m-P1B", "m-P2B"]
    assert len(split.pieces) == 16
    assert [(p.tier, p.index) for p in split.pieces[7:9]] == [(0, 7), (1, 0)]
    a, b = split.pieces[0], split.pieces[8]
    assert a.rim is not None and b.rim is None and "bottom" in b.edges
    # The rim tier keeps the footprint; tops and bottoms are sewn edge to edge.
    assert _length(a.edges["top"]) == pytest.approx(_length(b.edges["bottom"]), abs=1e-3)
    checks = {c.name: c for c in split.checks}
    assert checks["split seam match"].passed and checks["skin seam match"].passed
    assert checks["rim length"].passed
    # Splitting keeps the skin: the same area, the marks on the rim tier only.
    assert sum(p.surface_area for p in split.pieces) == pytest.approx(
        sum(p.surface_area for p in whole.pieces), rel=1e-6
    )
    assert {m.piece[-1] for m in split.marks} == {"A"}


def test_splits_and_a_cap_together() -> None:
    d = _design((0.4, 0.7), cap=0.15)
    tiers = sorted({p.tier for p in d.pieces if p.role == "panel"})
    assert tiers == [0, 1, 2] and d.pieces[-1].role == "tip"
    assert {c.name: c for c in d.checks}["cap seam match"].passed
    # The top tier meets the cap; its seam ticks are on the cap's edge.
    assert len(d.pieces[-1].seam_points) == 8


@pytest.mark.parametrize(("lean", "splits"), [(35.0, (0.2,)), (0.0, (0.97,))])
def test_a_split_below_the_footprint_or_into_the_cap_is_refused(
    lean: float, splits: tuple[float, ...]
) -> None:
    """A leaning shape's footprint climbs up one side (here to 63 % of its height); the
    cap starts at 97 %. The refusal says between which percentages a split may lie."""
    shape = FreeformShape("m", Placement(2, EQUATOR, lean_deg=lean), REF, 8, 2, 0.15, splits=splits)
    with pytest.raises(PrimitiveError, match="between .*% and .*% of the shape's height"):
        design_primitive(shape, SPHERE)


def test_the_split_shape_sews_and_simulates_as_one_skin() -> None:
    d = _design((0.4, 0.7), cap=0.15)
    check = verify_sewing(sewing_plan(d))
    assert check.passed, check.problems
    spec = primitive_appendage(d, 0.1, load_tape=GENERIC_TAPE, rim_tape=GENERIC_TAPE)
    am = build_appendage(spec, HOT, {"host": GENERIC_FABRIC, "skin": GENERIC_FABRIC})
    skin = am.model.triangles[am.skin_triangles]
    edges = np.sort(np.concatenate([skin[:, [0, 1]], skin[:, [1, 2]], skin[:, [2, 0]]]), axis=1)
    uniq, count = np.unique(edges, axis=0, return_counts=True)
    free = uniq[count == 1]
    assert np.isin(free, am.rim_nodes).all() and len(free) == len(am.rim_nodes)
    names = {s.name for s in am.model.seams}
    assert {"m:split 1", "m:split 2", "m:seam 1", "m:tip seam"} <= names
    rest = am.model.rest_uv[am.skin_triangles]
    area = 0.5 * (
        (rest[:, 1, 0] - rest[:, 0, 0]) * (rest[:, 2, 1] - rest[:, 0, 1])
        - (rest[:, 1, 1] - rest[:, 0, 1]) * (rest[:, 2, 0] - rest[:, 0, 0])
    )
    assert np.all(area > 0.0)
    assert area.sum() == pytest.approx(sum(p.flat_area for p in d.pieces), rel=0.02)
    shown = designed_display(d)
    assert shown.tier is not None and set(shown.tier.tolist()) == {0, 1, 2}


def test_a_split_mesh_shape_exports_a_pack_that_passes_the_qa(tmp_path: Path) -> None:
    from envelopelab.export.build_pack import export_build_pack
    from envelopelab.export.qa import check_pack
    from envelopelab.project.gore_design import standard_gore_design

    design = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)
    from envelopelab.features.primitives import EnvelopeSurface

    surface = EnvelopeSurface.from_design(design)
    shape = FreeformShape("pod", Placement(3, 12.0), REF, 8, 2, 0.15, splits=(0.5,))
    export_build_pack(design, [design_primitive(shape, surface)], tmp_path)
    assert check_pack(tmp_path) == []
    index = json.loads((tmp_path / "cad" / "index.json").read_text(encoding="utf-8"))
    files = {s["file"] for s in index["sheets"]}
    assert {"cad/pod-P1A.dxf", "cad/pod-P1B.dxf", "cad/pod-TIP.dxf"} <= files
    stages = {s["stage"] for s in index["sewing"]["pod"]["steps"]}
    assert stages == {"ring A", "ring B", "A to B", "tip", "rim"}
