# ADR-0080: Appliqué and crown-cap outlines drawn with anchors and handles

- Status: Accepted
- Date: 2026-12-19

## Context
ADR-0076 introduced one curve model of anchors and tangent handles. ADR-0077 and ADR-0079
used it for revolved special shapes and the envelope profile. Appliqués (overlays,
ADR-0056) and crown caps (ADR-0054) still take their outline as a circle, an ellipse, a
rectangle, corner points (straight or smoothed by a spline through them) or an imported
outline. Shaping a logo or a leaf-shaped cap means many corners and no control of the
curve between them.

## Decision
* A new outline kind `curve` for overlays (`OverlaySpec.outline`) and crown caps
  (`CrownShapeSpec.kind`), with the outline kept as a `CurveSpec` in a new `curve` field
  (project format 16). The field is left out of the file while unset, so every other
  outline is stored as before; format 1–15 files read unchanged.
* An overlay curve is in m about the patch centre and is stored unturned; `turn_deg`
  still turns it. It is closed, except with mirror axes (`symmetry` > 0): then it is the
  open run of one slice from the first axis to the second. Its end anchors are taken onto
  their axes (`on_axes`) and the slice is mirrored as a symmetric polygon is
  (`symmetric_polygon`, without the 1 mm corner snap, which would fold the densely drawn
  points near an axis).
* A crown-cap curve is closed, in m across and up from where the panels meet. It is
  drawn to size (not scaled to the cap diameter) and resolved as a polygon through its
  drawn points (`CrownShape("polygon")`), so the cap cutting code is unchanged.
* A curve is drawn with 24 points per span (`CURVE_SAMPLES`).
* Choosing *Anchors and handles* converts the present outline, drawn the same: a circle
  or ellipse as four exact quarter arcs; a rectangle or straight polygon by its corners;
  a smooth polygon, an imported outline or a footprint fitted within 1 mm
  (`as_curve`, `crown_curve`). A symmetric polygon keeps its axes; a slice whose end
  corner lies off its axis gets the point where its edge crosses the axis.
* Scale models scale the anchors and handles; a mirror twin's crown curve is mirrored
  across the gores, handles included.
* **GUI:** the overlay editor and the crown box show the shared curve editor and its
  tools for a curve outline; the overlay's scale dial scales the curve.

## Consequences
* Appliqués and shaped caps can be drawn with a few anchors and handles, and their
  existing outlines convert without visible change (area within 0.5 %, extent within
  1 mm; tests).
* Choosing another outline drops the curve; there is no conversion back except through
  the other kinds' own values.
* A symmetric curve's number of axes is chosen on the polygon before it becomes a curve.
* Shape files cannot give a crown curve yet.
* Manual panel outlines (`ManualOutline`) are not anchor curves yet; their seams must
  match point for point, which needs its own decision.
