# ADR-0081: Manual panel outlines shaped by their side with anchors

- Status: Accepted
- Date: 2026-12-20

## Context
A manual outline override (ADR-0008) replaces a row's finished outline by a polygon of
`2k` points: the right side up, the left side down. It is edited by dragging those points
one at a time. Every gore is cut from the same piece, so a row's left side is sewn to the
right side of the next gore's copy; a point moved on one side and not the other makes
the vertical seam mismatch. ADR-0076 to ADR-0080 put anchor curves into every other
outline.

## Decision
* `ManualOutline` gains an optional `side` (project format 17): the right side as an open
  `CurveSpec`, from the bottom-right corner to the top-right corner, panel coordinates
  (m). It is left out of the file while unset.
* The stored `points` are still the override's outline, drawn from the side
  (`side_outline`): the curve with 24 points per span, then its mirror image across the
  centreline (x = 0). The DXF, the simulation, the flattening and the seam audit read
  `points` as before and need no change. Both vertical seam sides have one length by
  construction.
* The top and bottom edges stay straight between the corners. The layout joins them by
  one segment, and the rows above and below have straight edges too; the existing
  sewn-length check covers them.
* A side must rise from its first anchor to its last and stay on its side of the
  centreline; otherwise the edit is refused.
* New edit `set_manual_side` (no side: start from the present outline, the generated side
  fitted within 0.5 mm, or a point override's right side as corner anchors).
  `set_manual_outline` with dragged points drops the side.
* Scale models scale the side; the pattern editor shows the shared curve editor in
  mirror mode under the selected row.

## Consequences
* A row's outline can be reshaped with a few anchors without breaking the vertical seam.
* Curved top and bottom edges are not offered; they need a new outline layout and the
  neighbouring rows' edges to follow.
* Asymmetric panels stay possible only as point overrides.
