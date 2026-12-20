# ADR-0075: Concave parts of a revolved profile

- Status: Accepted
- Date: 2026-11-29

## Context
A revolved shape's outline can curve away from its axis, as at the neck between a stalk
and a ball. There the surface is saddle-shaped (curved inwards along the meridian, round
the axis outwards): its gores are hard to sew, and builders put a horizontal split at
the neck. They placed it by eye, by dragging the split in the profile editor.

## Decision
* `concave_parts(spec)` (`envelopelab.project.shape_profile`) resamples the skin meridian
  evenly along its arc length \(s\), smooths the tangent's turning angle
  \(\theta = \operatorname{atan2}(\zeta', \rho')\) over 1 % of the length
  (`CONCAVE_WINDOW`, assumed) and takes its rate \(\kappa = d\theta/ds\): positive
  turning towards the axis (convex), negative away from it (concave).
* A concave part is a run with \(\kappa < -1/S\) (\(S\) the meridian's length: a bend
  sharper than a circle that large) turning at least 5° in all (`MIN_CONCAVE_BEND`,
  assumed). Each is reported by its start, its sharpest point and its end (split
  fraction, radius and height), its total bend and its tightest radius of curvature.
* The profile tab draws each concave part over the outline (thick, amber), marks its
  three points with diamonds (with their coordinates as tooltips), lists them in a table
  with a summary line, and **Put a split at the selected point** moves the nearest split
  there (or adds one) in one undo step. A split dragged near one of the points snaps onto
  it (within 10 px on screen, and its fraction within 1 % of the length,
  `CONCAVE_SNAP`).

## Consequences
* A split can be put exactly at the neck (its sharpest point) or at the ends of the
  concave stretch, from coordinates instead of by eye.
* The detection is geometric only: it does not decide where a split should go; a very
  gentle concave bend (under 5°, or flatter than \(1/S\)) is not listed.
