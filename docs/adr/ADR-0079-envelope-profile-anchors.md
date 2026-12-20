# ADR-0079: Envelope profiles drawn with anchors and handles

- Status: Accepted
- Date: 2026-12-19

## Context
ADR-0076 introduced one curve model of anchors and tangent handles, and ADR-0077 used it
for revolved special shapes. The envelope's own meridian profile is still a list of
control points joined by a spline, straight segments or segments (ADR-0025). Shaping a
shoulder or a flat crown means adding points and moving many of them. The profile
editor also carries much more than the curve: constraint locks, panel rows, reference
outlines, solved-shape ghosts and the membrane check. The curve model has to fit in
without losing any of that.

## Decision
* A fourth *Profile between points* mode, `profile_interpolation: anchors` (design schema
  10). `GoreSpec.profile_handles` gives every control point a `ProfileHandles`: the
  incoming and outgoing handles relative to the point ((radius, height) m) and its kind
  (smooth, symmetric or corner). The control points stay the anchors, so the locks,
  tables, soft selection, rows and every other tool that reads control points work
  unchanged. Version-9 files migrate unchanged; `profile_handles` is set only in this
  mode.
* The profile is the Bézier path sampled by arc length (`envelopelab.curves.meridian`).
* Switching modes keeps the curve where it can:
  * **Spline → anchors** is exact: each spline span is a cubic polynomial in the chord
    parameter, so it becomes a Bézier span with handles of a third of the span's
    parameter length times its derivative.
  * **Straight segments → anchors**: spans without handles.
  * **Segments → anchors**: lines stay straight, and curves and arcs are fitted within
    0.2 mm, keeping every joint as an anchor.
  * **Anchors → segments**: a line where a span is straight, otherwise a curve.
* **Locks** correct the profile with a map of the points (scale across, scale up, or
  fuller). Each handle maps with the Jacobian of that map at its anchor, so a smooth
  anchor stays smooth (`apply_locks_layout`).
* **Edits:**
  * Points can be moved, scaled, rotated, straightened, smoothed, inserted (a span
    split, which leaves the curve unchanged), deleted (the two spans refitted) and
    simplified (a refit within the tolerance).
  * New edits: `set_profile_handle`, `set_anchor_kind` and `curve_profile_span`.
* **Solved-shape updates:** *Adopt* and *Fit to flight shape* write anchors that draw the
  fitted spline exactly. *Snap to a shape that holds* does the same. *Compensate* refuses
  an anchor profile, as it refuses a segment profile.
* **GUI:** the gore editor's own canvas, not the shared curve widget, shows the handles
  of the selected points and their neighbours. Handles can be dragged, and the right-click
  menu offers point kinds and straight or curved spans. The table gets a *point kind*
  column. The canvas keeps every overlay it already had, and handle dragging uses the
  shared core (`move_handle`).

## Consequences
* A builder can shape the envelope profile with a few anchors and their handles. The
  locks still hold, and nothing is converted until they choose *Anchors and handles*.
* Designs in the other modes give bit-identical results: the lock correction is the same
  code path when no handles are present.
* A smooth anchor whose profile still turns (for example a zero-length handle beside a
  curved span) is reported as a `profile_kink` warning, as for segment profiles.
* Shape files cannot describe anchor profiles yet, as for segment profiles.
* The envelope profile does not yet offer the basic shapes of ADR-0078; that remains
  future work.
