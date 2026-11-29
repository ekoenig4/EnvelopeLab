# ADR-0072: Placements follow the envelope

- Status: Accepted
- Date: 2026-11-29

## Context
A special shape, an overlay and a symmetry axis are placed by gore number, fraction across
the gore and tape position from the mouth in metres. Changing the gore count kept the gore
number (so the shape turned round the balloon), and a resize or a new profile kept the
tape position in metres (so the shape slid up or down the balloon). Builders expected the
layout to stay where it was on the new envelope.

## Decision
* Every design edit (`ProjectSession.edit`) compares the gore count :math:`N` and the
  load-tape length :math:`L` before and after. When either changes, every shape and
  overlay keeps its share of the turn and of the tape,
  \(g' = g\,N'/N\), \(s' = s\,L'/L\) (gore position \(g\) in gore widths from the first
  seam), and every symmetry axis keeps its angle, \(\ell' = \ell\,N'/N\)
  (`follow_envelope`). Mirror twins are then mirrored again across the moved axes.
* Sizes, leans, seam turns and feed holes (placed from the base point, ADR-0071) are kept;
  shapes are not scaled.
* The move is part of the same undo step as the design edit. Edits that keep \(N\) and
  \(L\) leave the placements bit for bit as they were. Restoring a snapshot or a version
  restores its own placements.

## Consequences
* A shape centred on a gore lands between gores when the count changes by a non-multiple
  (12 to 16 gores: gore 4's centre becomes gore 5 one third across); move it on to a gore
  centre if the pattern should be centred.
* The shape keeps its size in metres: on a much larger or smaller envelope it may need
  resizing, and its footprint may cross different panels.
