"""Congruence of flat pattern outlines (shared templates for identical pieces)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from envelopelab.geometry.congruence import (
    DEFAULT_TOLERANCE,
    group_congruent,
    hausdorff,
    match_outline,
)


def _gore(width: float = 0.6, height: float = 1.4, lean: float = 0.0) -> np.ndarray:
    """A gore-like outline (m): curved sides narrowing to a point, not symmetric when
    ``lean`` is not 0."""
    t = np.linspace(0.0, 1.0, 60)
    half = 0.5 * width * np.sin(np.pi * (0.5 + 0.5 * t)) ** 0.7
    right = np.column_stack([half + lean * t**2, height * t])
    left = np.column_stack([-half[::-1] + lean * t[::-1] ** 2, height * t[::-1]])
    return np.vstack([right, left[1:-1]])


def _turn(points: np.ndarray, angle: float, shift: tuple[float, float]) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    out: np.ndarray = points @ np.array([[c, -s], [s, c]]).T + np.array(shift)
    return out


def test_a_moved_and_turned_piece_matches_without_turning_over() -> None:
    a = _gore(lean=0.1)
    b = np.roll(_turn(a, 2.1, (5.0, -3.0)), 17, axis=0)
    match = match_outline(a, b)
    assert match is not None and not match.mirrored
    assert match.deviation <= DEFAULT_TOLERANCE
    np.testing.assert_allclose(match.apply(b), np.roll(a, 17, axis=0), atol=2e-4)


def test_a_mirror_image_matches_with_the_template_turned_over() -> None:
    a = _gore(lean=0.1)
    mirror = (a * [-1.0, 1.0])[::-1]  # turned over, still counter-clockwise
    b = _turn(mirror, -0.4, (1.0, 2.0))
    assert match_outline(a, b, allow_mirror=False) is None  # not the same piece unturned
    match = match_outline(a, b)
    assert match is not None and match.mirrored
    # Every point of the turned-over piece lies on the template's outline.
    assert hausdorff(a, match.apply(b), 1e-4) <= DEFAULT_TOLERANCE


def test_pieces_differing_by_more_than_the_tolerance_do_not_match() -> None:
    a = _gore()
    wider = _gore(width=0.6 + 2 * 1.5e-3)  # 1.5 mm wider each side
    assert match_outline(a, wider) is None
    assert match_outline(a, wider, tolerance=3e-3) is not None
    assert match_outline(a, _gore(height=1.4 + 5e-3)) is None
    with pytest.raises(ValueError, match="tolerance"):
        match_outline(a, a, tolerance=0.0)


def test_sub_millimetre_differences_still_match() -> None:
    a = _gore(lean=0.05)
    rng = np.random.default_rng(3)
    b = a + rng.uniform(-3e-4, 3e-4, a.shape)
    match = match_outline(a, b)
    assert match is not None and match.deviation <= DEFAULT_TOLERANCE


def test_groups_keep_order_and_carry_each_motion() -> None:
    a = _gore(lean=0.1)
    other = _gore(width=0.9)
    mirror = _turn((a * [-1.0, 1.0])[::-1], 1.0, (0.3, 0.0))
    groups = group_congruent([a, other, _turn(a, 0.5, (2.0, 2.0)), mirror])
    assert [[i for i, _m in g] for g in groups] == [[0, 2, 3], [1]]
    assert groups[0][0][1] is None
    assert [m.mirrored for _i, m in groups[0][1:] if m is not None] == [False, True]
    only_same_side = group_congruent([a, mirror], allow_mirror=False)
    assert [[i for i, _m in g] for g in only_same_side] == [[0], [1]]


@settings(max_examples=25, deadline=None)
@given(
    angle=st.floats(-math.pi, math.pi),
    dx=st.floats(-10.0, 10.0),
    dy=st.floats(-10.0, 10.0),
    roll=st.integers(0, 150),
    flip=st.booleans(),
)
def test_any_rigid_motion_of_a_piece_is_found(
    angle: float, dx: float, dy: float, roll: int, flip: bool
) -> None:
    a = _gore(lean=0.12)
    b = (a * [-1.0, 1.0])[::-1] if flip else a
    b = np.roll(_turn(b, angle, (dx, dy)), roll % len(b), axis=0)
    match = match_outline(a, b)
    assert match is not None and match.mirrored == flip
    assert match.deviation <= DEFAULT_TOLERANCE


def test_a_score_chooses_among_the_turns_of_a_round_disc() -> None:
    """A disc fits itself at any turn; the score (here: where a mark lands) picks one."""
    t = np.linspace(0.0, 2.0 * np.pi, 90, endpoint=False)
    disc = 0.3 * np.column_stack([np.cos(t), np.sin(t)])
    mark = np.array([[0.25, 0.0]])
    turned = _turn(disc, 1.234, (2.0, 0.0))
    turned_mark = _turn(mark, 1.234, (2.0, 0.0))

    def miss(m: object) -> float:
        from envelopelab.geometry.congruence import OutlineMatch

        assert isinstance(m, OutlineMatch)
        return float(np.linalg.norm(m.apply(turned_mark) - mark))

    match = match_outline(disc, turned, score=miss)
    assert match is not None and not match.mirrored
    assert miss(match) < 0.01  # the mark lands on the mark (within a sample spacing)
