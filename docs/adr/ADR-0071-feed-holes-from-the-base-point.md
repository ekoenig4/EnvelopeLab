# ADR-0071: Feed holes placed from the shape's base point

- Status: Accepted
- Date: 2026-11-29

## Context
A special shape's extra feed holes were stored at envelope positions (gore, tape position,
fraction across the gore). Moving the shape left them behind, often outside the new
footprint, and the builder had to retype every hole. Builders asked for the holes to
follow the shape.

## Decision
* A feed hole (`FeedHole`) is stored as distances from the shape's base point: `across`,
  m round the envelope along the parallel through the hole (positive towards the next
  gore), and `up`, m up the tape (negative: down), with its radius. The envelope position
  is
  \(s = s_0 + \Delta_{up}\), \(\theta = \theta_0 + \Delta_{across} / r(s)\)
  (`hole_position`; `relative_hole` is the inverse, the turn taken the short way round).
* The distances are fixed: moving the shape (or its group) carries the holes, a mirror
  twin's holes have `across` negated, and resizing the shape leaves them where they are
  relative to the base point.
* A hole moved off the envelope is refused when the shape is placed.
* Project format 14. Older files have their holes converted on that state's envelope when
  read. Shape files take either form: `{across, up, radius}` from the base point, or the
  old `{gore, row, at|above, across, radius}` on the envelope, converted when read.
* The shapes panel types the two distances and the radius and shows, read only, where
  each hole lands (gore and panel row, or tape position).

## Consequences
* Moving a shape never strands its holes.
* A shape's saved simulation key changes once when an older file with extra feed holes
  is read (its data changes form), so that run shows as out of date until re-run.
* The distances are measured on the envelope: a hole far up or down the tape from the base
  point keeps its distance along the parallel, not its angle round the axis.
