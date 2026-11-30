# ADR-0078: Basic shapes for revolved profiles

- Status: Accepted
- Date: 2026-11-30

## Context
With anchor curves (ADR-0076, ADR-0077) a revolved profile is edited as a few anchors,
but it still had to be drawn by hand from whatever profile the shape started with.
Builders asked for basic shapes (a circle, a triangle, ...) to create profiles from, and
to build profiles from pieces (a ball on a stalk).

## Decision
* `envelopelab.curves.shapes`: circular and elliptical arcs as cubic spans of at most
  90° with handles \( \tfrac43 \tan(\theta/4) R \) (radial error under
  \( 2.7\times10^{-4} R \)), straight runs, and joining pieces end to start.
* Whole profiles (`profile_from_shape`), base on the base circle, tip on the axis:
  **circle** (a ball of a diameter on an opening), **ellipse** (an ellipsoid of a width
  and height above its opening), **triangle** (a cone), **rectangle** (a cylinder with a
  flat top) and **teardrop** (a ball drawn by straight tangents to a point at a height).
* Pieces: from a selected anchor to the axis (`shape_top`: a ball of a diameter, an
  ellipsoid of a width and height above the anchor, a cone point at a height above it, or
  a flat top), and between two neighbouring anchors (`shape_span`: a straight line or an
  arc of a circle of a radius, bulging away from the axis or towards it). The anchors
  where a piece joins become corners.
* The Profile tab: **Start from a shape…** (points page) and **New from a shape…** /
  **Shape the selection…** (anchors page) open one dialog that only collects the shape and
  its sizes (starting from the current profile's, `profile_sizes`); each is one undo step
  and leaves ordinary anchors to keep editing.

## Consequences
* A profile can be started or built in a few clicks (a stalk, a ball on it, a waist).
* No file-format change: shapes become anchors in the existing curve (format 15).
* Sizes a shape cannot take (an opening wider than the ball, a teardrop point inside its
  ball, a ball narrower than where it starts) are refused with the limit.
