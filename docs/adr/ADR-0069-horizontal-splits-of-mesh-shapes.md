# ADR-0069: Horizontal splits of mesh-form special shapes

- Status: Accepted
- Date: 2026-11-29
- Supersedes: the "no horizontal splits for mesh shapes" clause of ADR-0040

## Context
ADR-0040 gave the parametric shapes horizontal splits (every gore or panel cut across into
tiers, labelled `A` at the rim) and refused them for mesh shapes, whose panels had to be
discs from the footprint to the pole. Builders cut a large mesh panel across to fit the
print roll or to change colour, as for a revolved profile, and asked for the same. A mesh
has no meridian, so a split cannot be a fraction of the profile's length.

## Decision
* A mesh shape's `splits` (the same project field, no format change) are fractions of the
  height of its top above the base point along its axis: split *i* is the plane square to
  the axis at :math:`h_i = f_i H`, :math:`H` the height where the seam line leaves the mesh.
* `build_mesh_skin` cuts the skin along each plane after the seams; every tier's panel is a
  disc bounded by its bottom (footprint or split), two seams and its top (split, cap edge
  or pole), flattened by the same LSCM + ARAP with true-length boundary. A split below the
  footprint (plus 1 % of the height) or into the cap is refused with the allowed range.
* The pieces, labels (`<name>-P3B`), checks (`split seam match`), sub-model (shared split
  nodes, seams `split i`), 3D display (tiers and split lines), sewing guide (tier on tier,
  ADR-0068) and build pack follow the parametric shapes. The editor's splits table is
  enabled for mesh shapes, in per cent of the height (no metres along a skin).

## Consequences
* A mesh panel too long for the print roll can be split, as a revolved one.
* Splitting changes no designed surface (the pieces' 3D areas add up to the unsplit
  skin's); seams across a split are flattened from both sides at their true length.
* Unsplit mesh shapes are cut as before.
