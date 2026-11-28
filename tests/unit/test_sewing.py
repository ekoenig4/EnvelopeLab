"""Sewing a special shape's skin step by step, and checking that the steps work
(ADR-0068): followed virtually, they must sew one skin whose only opening is the rim."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from envelopelab.export.sewing import (
    SewingPlan,
    in_order,
    plan_from_dict,
    sewing_plan,
    tip_edges,
    verify_sewing,
)
from envelopelab.features.primitives import (
    Dome,
    EnvelopeSurface,
    Placement,
    PrimitiveDesign,
    Tube,
    design_primitive,
)
from envelopelab.project.gore_design import standard_gore_design

DESIGN = standard_gore_design("generic", 2000.0, 17.0, 16.0, 12, 6)
SURFACE = EnvelopeSurface.from_design(DESIGN)


@pytest.fixture(scope="module")
def ear() -> PrimitiveDesign:
    """A split dome: two tiers meeting in a point (no tip disc)."""
    return design_primitive(
        Dome("ear", Placement(3, 12.0), 1.0, 1.2, gores=6, splits=(0.4,)), SURFACE
    )


@pytest.fixture(scope="module")
def horn() -> PrimitiveDesign:
    """A tube closed by a tip disc."""
    return design_primitive(Tube("horn", Placement(7, 10.0), 0.8, 0.3, 2.0), SURFACE)


def test_every_seam_is_listed_once_in_sewing_order(ear: PrimitiveDesign) -> None:
    plan = sewing_plan(ear)
    stages = [s.stage for s in plan.steps]
    # Ring A (6 seams), ring B (6), B onto A piece by piece (6), the rim last.
    assert stages == ["ring A"] * 6 + ["ring B"] * 6 + ["A to B"] * 6 + ["rim"]
    assert [s.number for s in plan.steps] == list(range(1, 20))
    first = plan.steps[0]
    assert (first.a[0].piece, first.a[0].edge) == ("ear-G1A", "right")
    assert (first.b[0].piece, first.b[0].edge) == ("ear-G2A", "left")
    assert "RIGHT edge of ear-G1A" in first.text and "outsides together" in first.text
    assert "closes the ring A" in plan.steps[5].text  # G6A + G1A
    # Every edge of every piece appears exactly once (the rim in the last step).
    used = [(s.piece, s.edge) for step in plan.steps for s in (*step.a, *step.b)]
    every = [(p, e) for p, named in plan.edges.items() for e in named]
    assert sorted(used) == sorted(every)
    rim = plan.steps[-1]
    assert not rim.b and rim.length_b == pytest.approx(plan.footprint)


def test_the_tip_disc_is_split_at_its_ticks_and_sewn_piece_by_piece(horn: PrimitiveDesign) -> None:
    tip = next(p for p in horn.pieces if p.role == "tip")
    edges = tip_edges(tip.finished, tip.seam_points)
    assert list(edges) == ["t1", "t2", "t3", "t4"]
    for k, (a, b) in enumerate(
        zip(edges.values(), list(edges.values())[1:] + [edges["t1"]], strict=True)
    ):
        np.testing.assert_allclose(a[-1], b[0], atol=1e-9)  # each ends where the next starts
        np.testing.assert_allclose(a[0], tip.seam_points[k], atol=1e-6)
    total = sum(float(np.linalg.norm(np.diff(e, axis=0), axis=1).sum()) for e in edges.values())
    ring = np.vstack([tip.finished, tip.finished[:1]])
    # The ticks sit between outline points: the split edges add chords of a few um.
    assert total == pytest.approx(
        float(np.linalg.norm(np.diff(ring, axis=0), axis=1).sum()), abs=1e-5
    )
    plan = sewing_plan(horn)
    tips = [s for s in plan.steps if s.stage == "tip"]
    assert [(s.a[0].piece, s.b[0].edge) for s in tips] == [
        (f"horn-P{k}", f"t{k}") for k in range(1, 5)
    ]
    assert all(s.length_a == pytest.approx(s.length_b, abs=3e-3) for s in tips)


@pytest.mark.parametrize("which", ["ear", "horn", "point"])
def test_followed_as_written_the_steps_sew_one_skin_open_only_at_the_rim(
    which: str, ear: PrimitiveDesign, horn: PrimitiveDesign
) -> None:
    design = {
        "ear": ear,
        "horn": horn,
        "point": design_primitive(Dome("pt", Placement(9, 12.0), 0.6, 0.8, gores=5), SURFACE),
    }[which]
    check = verify_sewing(sewing_plan(design))
    assert check.passed, check.problems
    assert check.euler == 1 and check.boundary_loops == 1
    assert check.worst_mismatch <= 3e-3
    assert check.rim_length > 0.0 and check.summary().startswith("VERIFIED")


def _broken(plan: SewingPlan, how: str) -> SewingPlan:
    p = copy.deepcopy(plan)
    if how == "wrong start":
        s = p.steps[2]
        p.steps[2] = replace(s, b=(replace(s.b[0], start="top"),))
    elif how == "missing seam":
        p.steps.pop(4)
    elif how == "wrong piece":
        s = p.steps[0]
        p.steps[0] = replace(s, b=(replace(s.b[0], piece="ear-G3A"),))
    elif how == "ring left open":
        p.steps.pop(5)
    return p


@pytest.mark.parametrize(
    ("how", "fails"),
    [
        ("wrong start", "consistent orientation"),
        ("missing seam", "every edge sewn once (or the rim)"),
        ("wrong piece", "every edge sewn once (or the rim)"),
        ("ring left open", "the rim is the only opening"),
    ],
)
def test_wrong_instructions_are_caught(ear: PrimitiveDesign, how: str, fails: str) -> None:
    check = verify_sewing(_broken(sewing_plan(ear), how))
    assert not check.passed and not check.checks[fails]
    assert check.summary().startswith("NOT VERIFIED")


def test_edges_read_back_in_any_order_or_direction_are_chained(ear: PrimitiveDesign) -> None:
    plan = sewing_plan(ear)
    named = plan.edges["ear-G1A"]
    shuffled = {k: (v[::-1] if k == "left" else v) for k, v in reversed(list(named.items()))}
    chained = in_order(shuffled)
    ring = list(chained.values())
    for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
        np.testing.assert_allclose(a[-1], b[0], atol=1e-9)
    # The plan written to the index reads back and checks the same.
    again = plan_from_dict("ear", json.loads(json.dumps(plan.as_dict())))
    assert verify_sewing(
        again, {k: dict(reversed(list(v.items()))) for k, v in plan.edges.items()}
    ).passed


def test_the_pack_lists_the_steps_and_its_qa_follows_them(
    tmp_path: Path, horn: PrimitiveDesign
) -> None:
    from envelopelab.export.build_pack import export_build_pack
    from envelopelab.export.qa import check_pack

    export_build_pack(DESIGN, [horn], tmp_path)
    path = tmp_path / "cad" / "index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    steps = index["sewing"]["horn"]["steps"]
    assert steps[0]["a"] == [{"piece": "horn-P1", "edge": "right", "start": "bottom"}]
    assert check_pack(tmp_path) == []
    # A pack whose steps would not close the skin fails its QA.
    steps.pop(1)
    path.write_text(json.dumps(index), encoding="utf-8")
    assert any(f.check == "sewing" for f in check_pack(tmp_path))
