# ADR-0077: Revolved profiles as anchor curves

- Status: Accepted
- Date: 2026-11-29

## Context
A revolved special shape's profile is a list of points joined by a chord-length spline
(or straight lines). A shape with a stalk, a neck and a ball takes 30 or more points,
and reshaping it means moving many of them. ADR-0076 introduced one curve model of
anchors and tangent handles and a shared editor; revolved shapes are its first user.

## Decision
* `RevolvedShape.curve` (project format 15): the profile as a `CurveSpec` (open, base
  first), left out of the data while unset. When set, `profile` is kept equal to its
  anchor points (so code reading the points sees the anchors) and `smooth` is ignored;
  the primitive's meridian is the curve sampled densely and spaced evenly along its arc
  length. The first anchor must lie on the base circle and only the last on the axis.
* **Convert to anchors** fits the whole profile (to the tip, not cut at a cap) within a
  tolerance the builder sets (default 1 mm; `profile_to_curve`, Schneider's fit); a
  profile of straight segments keeps its points as corners. **Back to points** writes the
  curve back as 41 points a smooth spline passes through (`curve_to_points`).
* The Profile tab then shows the shared curve editor with the shape's rules
  (`constrain_curve`: the base anchor on the base circle, every anchor at least 1 mm
  from the axis, a tip on the axis kept there), its splits (dragged on the mirror side,
  snapping to concave points) and its concave parts.
* Scale models scale the curve; a two-anchor curve with handles is not treated as a
  straight frustum.

## Consequences
* A 32-point antenna profile is edited as about 10 anchors (within 1 mm).
* Shapes without a curve, and their results, are unchanged; format 14 files read with
  point profiles. Converting changes the profile by at most the tolerance.
* Shape files and the mesh-to-revolved conversion still produce point profiles.
