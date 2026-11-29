# ADR-0076: One curve model of anchors and tangent handles

- Status: Accepted
- Date: 2026-11-29

## Context
Profiles and outlines are stored and edited as dense point lists, each with its own
interpolation (chord-length cubic splines in two copies, two Catmull-Rom variants, line
/ arc / curve segments for the envelope only) and its own canvas code. A special-shape
antenna has 32 points; shaping its neck or ball means moving many of them. Builders
asked for one expressive way to create and modify every profile.

## Decision
* A new package, `envelopelab.curves`: cubic Bézier paths of anchors with tangent
  handles (smooth, symmetric or corner anchors; straight spans with zero handles), open
  or closed; exact evaluation and curvature; edits that keep the curve where they should
  (insert by de Casteljau, delete by an exact span merge, handle moves that respect the
  anchor kind, soft selection shared with `geometry.profile_editing`); and fitting of a
  dense polyline to few anchors within a tolerance (Schneider's algorithm with a merge
  pass). The stored form is `CurveSpec` (anchors with `point`, `handle_in`,
  `handle_out`, `kind`; `closed`).
* The library is adopted in phases, each place keeping its existing data and results
  until a curve is set: one shared editor widget, then revolved special shapes, then the
  envelope profile (as a new profile mode), then appliqués, crown caps and manual panel
  outlines. Each place adds its own rules (an end on the axis, the base on the base
  circle) on top of the shared edits.

## Consequences
* One maths and one editor for every hand-edited curve; few anchors to drag.
* Existing designs are unchanged: their point lists and interpolation remain valid, and
  a curve is only used once a place is converted (fitted within a tolerance the builder
  chooses).
* File formats gain an optional curve where they adopt it (with their own ADRs and
  migrations).
