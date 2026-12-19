"""Editing a design whose profile is drawn by anchors and tangent handles
(``profile_interpolation: anchors``, ADR-0079)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from envelopelab.curves.meridian import (
    ProfileHandle,
    anchor_kinks,
    anchor_path,
    anchor_points,
    scaled_handles,
    spline_handles,
)
from envelopelab.design.model import (
    CURRENT_SCHEMA_VERSION,
    dump_design_document,
    load_design_document,
)
from envelopelab.geometry.gore import MeridianProfile
from envelopelab.geometry.profile_editing import profile_deviation
from envelopelab.project import edits
from envelopelab.project.gore_design import (
    AnchorLayout,
    apply_locks_layout,
    control_arrays,
    design_findings,
    design_profile,
    design_volume,
    profile_layout,
)
from envelopelab.project.model import ConstraintLocks
from envelopelab.project.session import ProjectSession
from envelopelab.project.templates import new_design

POINTS = [(8.0 * math.cos(t), 8.0 * math.sin(t)) for t in np.linspace(-1.2, 1.3, 6).tolist()]


def session(interpolation: str = "spline") -> ProjectSession:
    design = new_design(
        "anchors",
        POINTS,
        gore_count=16,
        row_heights=[1.0] * 5,
        mouth_diameter=2 * POINTS[0][0],
        top_diameter=2 * POINTS[-1][0],
    )
    s = ProjectSession.new(design)
    edits.fit_rows(s)
    if interpolation != "spline":
        edits.set_profile_interpolation(s, interpolation)  # type: ignore[arg-type]
    return s


def handles(s: ProjectSession) -> tuple[ProfileHandle, ...]:
    assert s.design.gores is not None
    layout = profile_layout(s.design.gores)
    assert isinstance(layout, AnchorLayout)
    return layout.handles


def test_a_spline_becomes_anchors_that_draw_the_same_curve() -> None:
    s = session()
    before = design_profile(s.design)
    assert edits.set_profile_interpolation(s, "anchors")
    after = design_profile(s.design)
    assert len(handles(s)) == len(POINTS)
    # The same curve: well below 0.01 mm (the polylines differ only in their samples).
    assert profile_deviation(before, after) < 1e-5
    assert after.meridian_length == pytest.approx(before.meridian_length, rel=1e-7)
    assert after.volume == pytest.approx(before.volume, rel=1e-6)
    assert [h.kind for h in handles(s)][1:-1] == ["smooth"] * (len(POINTS) - 2)
    assert all(f.code != "profile_kink" for f in design_findings(s.design, s.patterns))


def test_straight_segments_become_anchors_without_handles() -> None:
    s = session("linear")
    before = design_profile(s.design)
    edits.set_profile_interpolation(s, "anchors")
    assert all(h.handle_in == h.handle_out == (0.0, 0.0) for h in handles(s))
    assert profile_deviation(before, design_profile(s.design)) < 1e-6


def test_segments_become_anchors_within_the_conversion_tolerance() -> None:
    s = session("segments")
    edits.set_profile_segment(s, 1, kind="arc", bulge=0.3)
    edits.set_profile_segment(s, 3, kind="line")
    before = design_profile(s.design)
    edits.set_profile_interpolation(s, "anchors")
    after = design_profile(s.design)
    assert profile_deviation(before, after) < 2.5e-4
    r, z = control_arrays(s.design)
    path = anchor_path(r, z, handles(s))
    # Every joint is still an anchor, and the line is still straight.
    for p in POINTS:
        assert min(math.hypot(a.point[0] - p[0], a.point[1] - p[1]) for a in path.anchors) < 1e-9
    assert any(path.is_straight(k) for k in range(path.spans))


def test_anchors_switched_to_segments_keep_their_straight_spans() -> None:
    s = session("linear")
    edits.set_profile_interpolation(s, "anchors")
    edits.curve_profile_span(s, 2)
    edits.set_profile_interpolation(s, "segments")
    assert s.design.gores is not None
    kinds = [seg.kind for seg in s.design.gores.profile_segments or []]
    assert kinds == ["line", "line", "curve", "line", "line"]


def test_moving_a_handle_reshapes_only_its_spans() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    before = design_profile(s.design)
    h = handles(s)[2]
    edits.set_profile_handle(s, 2, "out", (h.handle_out[0] * 1.5, h.handle_out[1] * 1.5))
    after = handles(s)
    # A smooth anchor's other handle stays opposite (same direction as before here).
    hin = np.asarray(after[2].handle_in)
    hout = np.asarray(after[2].handle_out)
    assert float(hin[0] * hout[1] - hin[1] * hout[0]) == pytest.approx(0.0, abs=1e-9)
    assert np.linalg.norm(hin) == pytest.approx(np.linalg.norm(h.handle_in), rel=1e-9)
    assert profile_deviation(before, design_profile(s.design)) > 1e-3
    # Points away from the changed spans did not move.
    r0, z0 = np.array(POINTS).T
    r, z = control_arrays(s.design)
    assert np.allclose(r, r0) and np.allclose(z, z0)


def test_the_profile_ends_have_no_outer_handles() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    with pytest.raises(ValueError, match="ends"):
        edits.set_profile_handle(s, 0, "in", (0.1, 0.1))
    with pytest.raises(ValueError, match="ends"):
        edits.set_profile_handle(s, len(POINTS) - 1, "out", (0.1, 0.1))


def test_handle_edits_need_an_anchor_profile() -> None:
    with pytest.raises(ValueError, match="Anchors and handles"):
        edits.set_profile_handle(session(), 2, "out", (0.1, 0.1))


def test_insert_keeps_the_curve_and_delete_refits_it() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    before = design_profile(s.design)
    edits.insert_control_point(s, 1)
    assert len(handles(s)) == len(POINTS) + 1
    assert profile_deviation(before, design_profile(s.design)) < 1e-5
    edits.delete_control_point(s, 2)
    assert len(handles(s)) == len(POINTS)
    assert profile_deviation(before, design_profile(s.design)) < 5e-3


def test_corners_and_straight_spans() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    edits.straighten_points(s, 1, 2)
    r, z = control_arrays(s.design)
    path = anchor_path(r, z, handles(s))
    assert path.is_straight(1)
    assert handles(s)[1].kind == handles(s)[2].kind == "corner"
    edits.set_anchor_kind(s, [1, 2], "smooth")
    assert handles(s)[1].kind == "smooth"


def test_scaling_points_turns_their_handles() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    h = handles(s)[3]
    edits.scale_points(s, [3], 2.0, 1.0)
    assert handles(s)[3].handle_out[0] == pytest.approx(2.0 * h.handle_out[0])
    assert handles(s)[3].handle_out[1] == pytest.approx(h.handle_out[1])


@pytest.mark.parametrize(
    "locks", [("volume",), ("volume", "height"), ("volume", "max_diameter", "height")]
)
def test_locks_hold_an_anchor_profile(locks: tuple[str, ...]) -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    before = design_profile(s.design)
    volume = design_volume(s.design)
    for name in locks:
        edits.set_lock(s, name, True)
    edits.move_points(s, [3], 0.6, 0.0)
    after = design_profile(s.design)
    assert design_volume(s.design) == pytest.approx(volume, rel=1e-3)
    if "height" in locks:
        assert after.height == pytest.approx(before.height, abs=1e-3)
    if "max_diameter" in locks:
        assert after.max_width == pytest.approx(before.max_width, abs=1e-3)
    # The handles were corrected with the points: no anchor became a kink.
    r, z = control_arrays(s.design)
    assert anchor_kinks(r, z, handles(s)) == []


def test_lock_corrections_scale_the_handles_with_the_points() -> None:
    r = np.array([p[0] for p in POINTS])
    z = np.array([p[1] for p in POINTS])
    layout = AnchorLayout(tuple(spline_handles(r, z)))
    target = MeridianProfile.from_points(*anchor_points(r, z, layout.handles, 2001)).height
    r2, z2, out = apply_locks_layout(r, z * 1.1, ConstraintLocks(height=target), None, layout)
    assert isinstance(out, AnchorLayout)
    k = (z2[-1] - z2[0]) / (1.1 * (z[-1] - z[0]))
    expected = scaled_handles(layout.handles, 1.0, k)
    for got, want in zip(out.handles, expected, strict=True):
        assert got.handle_out == pytest.approx(want.handle_out)


def test_simplify_keeps_the_profile_within_the_tolerance() -> None:
    s = session()
    for _ in range(3):
        edits.insert_control_point(s, 0)
    edits.set_profile_interpolation(s, "anchors")
    before = design_profile(s.design)
    result = edits.simplify_profile(s, 0.002)
    assert result.count < len(POINTS) + 3
    assert profile_deviation(before, design_profile(s.design)) <= 0.0025


def test_a_kinked_smooth_anchor_is_reported() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    hs = list(handles(s))
    hs[2] = ProfileHandle(hs[2].handle_in, (0.0, 0.0), "smooth")
    edits.set_control_points(s, POINTS, "kink", handles=hs)
    codes = [f.code for f in design_findings(s.design, s.patterns)]
    assert "profile_kink" in codes


def test_an_anchor_profile_round_trips_through_the_file() -> None:
    s = session()
    edits.set_profile_interpolation(s, "anchors")
    text = dump_design_document(s.design)
    loaded = load_design_document(text)
    assert loaded.schema_version == CURRENT_SCHEMA_VERSION == 10
    assert loaded.gores is not None and loaded.gores.profile_handles is not None
    assert profile_deviation(design_profile(loaded), design_profile(s.design)) == 0.0


def test_the_schema_refuses_missing_or_stray_handles() -> None:
    s = session()
    assert s.design.gores is not None
    with pytest.raises(ValueError, match="handles for every control point"):
        s.design.gores.model_validate(
            {**s.design.gores.model_dump(), "profile_interpolation": "anchors"}
        )
    edits.set_profile_interpolation(s, "anchors")
    assert s.design.gores is not None
    with pytest.raises(ValueError, match="need profile_interpolation 'anchors'"):
        s.design.gores.model_validate(
            {**s.design.gores.model_dump(), "profile_interpolation": "spline"}
        )


def test_a_profile_from_an_anchor_design_keeps_its_handles() -> None:
    source = session()
    edits.set_profile_interpolation(source, "anchors")
    edits.set_profile_handle(source, 2, "out", (0.5, 1.5))
    target = session("linear")
    edits.set_profile_from_design(target, source.design)
    assert handles(target) == handles(source)
    assert profile_deviation(design_profile(target.design), design_profile(source.design)) < 1e-9
