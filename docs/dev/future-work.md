# Future work

Ideas that were looked at and deliberately left for later. Each entry says why, so the
question does not have to be worked out again.

## Curved top and bottom edges on manual panel outlines

**Status:** not built (decided 2026-12-20, ADR-0081).

A manual outline override can be shaped by its side as anchors and handles, with the
left side mirrored. Its top and bottom edges stay straight between the corners.

**Why straight is enough for now**

* Panel rows are split at fixed tape positions, and a row laid flat has straight top and
  bottom edges. Every generated pattern already has straight horizontal seams, and the
  solver and seam checks are built on that.
* A horizontal seam only has to match the row next to it; both sides are straight and
  the same length. The gore sides and load tapes carry the shape and the main loads.
* The envelope's shape comes from the profile and the gore widths, which are editable.

**When curved edges would matter**

* Wavy or slanted colour bands made from panel seams. Appliqués (overlays) usually give
  the same look without changing the seams.
* Scalloped mouth or parachute edges. Those are separate parts (skirt, scoop, parachute)
  with their own patterns.
* Diagonal or spiral panel layouts. Curved edges are not enough for these: they need a
  different panel layout.
* Character and object shapes. The special-shapes module already makes pieces with
  curved and slanted edges.

**What building it would need**

* A new outline layout: today the top edge joins points `k - 1` and `k` of the `2k`-point
  outline with one segment (`outline_edges`).
* The neighbouring row's edge would have to follow the same curve, not only the same
  length.
* The seam would no longer lie at one tape position, so the 3D assembly and the
  simulation would have to model it, not only the flat pattern.
