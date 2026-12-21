"""CAD preview images: polylines drawn at once, pixel for pixel as segment by segment."""

from __future__ import annotations

import numpy as np

from envelopelab.export.cad import _polyline


def _reference(img: np.ndarray, q: np.ndarray, colour: tuple[int, int, int]) -> None:
    """One segment at a time, each sampled with ``np.linspace``."""
    h, w = img.shape[:2]
    for a, b in zip(q[:-1], q[1:], strict=True):
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
        xs = np.rint(np.linspace(a[0], b[0], n)).astype(int)
        ys = np.rint(np.linspace(a[1], b[1], n)).astype(int)
        keep = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        img[h - 1 - ys[keep], xs[keep]] = colour


def test_polylines_draw_the_same_pixels_as_segment_by_segment() -> None:
    rng = np.random.default_rng(7)
    for trial in range(200):
        q = rng.uniform(-50.0, 450.0, (int(rng.integers(2, 30)), 2))
        if trial % 3 == 0:
            q[:, 0] = q[0, 0]  # vertical segments
        if trial % 5 == 0:
            q = np.round(q)  # on pixel centres
        if trial % 7 == 0:
            q[1] = q[0]  # a segment of no length
        want = np.full((300, 400, 3), 255, dtype=np.uint8)
        got = want.copy()
        _reference(want, q, (200, 0, 0))
        _polyline(got, q, (200, 0, 0))
        assert np.array_equal(want, got), trial
